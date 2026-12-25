/* A closed command processor inside the font. No native process, filesystem,
 * environment, shell fallback or pattern matching against application code. */
#define _GNU_SOURCE
#include "lua.h"
#include <ctype.h>
#include <errno.h>
#include <setjmp.h>
#include <stdlib.h>
#include <string.h>

#include "command.h"
char **environment;
static jmp_buf leave;
static int exit_status;

char *__wrap_getenv(const char *key) {
  size_t n = strlen(key);
  for (char **e = environment; e && *e && strchr(*e, '='); e++)
    if (!strncmp(*e, key, n) && (*e)[n] == '=')
      return *e + n + 1;
  return NULL;
}

_Noreturn void __wrap_exit(int status) {
#ifdef FONTUI_JOBS
  if (running_job)
    job_end(status);
#endif
  if (!environment)
    __builtin_trap();
  exit_status = status;
  longjmp(leave, 1);
}

/* Parse one stage. Quoting is stripped only outside the other quote style.
 * Unquoted control and expansion syntax outside this grammar is rejected. */
const char *parse(const char *p, char *out, Command *c) {
  int redirect = -1;
  while (*p) {
    if (*p == ' ' || *p == '\t') {
      p++;
      continue;
    }
#ifdef FONTUI_JOBS
    if (*p == '&')
      break;
#endif
    if (*p == '|')
      break;
    if (*p == '<' || *p == '>' || !strncmp(p, "2>", 2)) {
      if (redirect != -1)
        return NULL;
      if (!strncmp(p, "2>&1", 4)) {
        if (c->path[2] || c->join)
          return NULL;
        c->join = 1;
        p += 4;
        continue;
      }
      redirect = (*p == '<' ? 0 : *p == '>' ? 1 : 2);
      if (c->path[redirect] || (redirect && c->join))
        return NULL;
      p += redirect == 2 ? 2 : 1;
      continue;
    }
    if (redirect != -1) {
      c->path[redirect] = out;
      redirect = -1;
    } else {
      if (c->argc == 128)
        return NULL;
      c->args[c->argc++] = out;
    }
    char quote = 0;
    while (*p && (quote || !strchr(" \t<>|", *p))) {
      char ch = *p++;
#ifdef FONTUI_JOBS
      if (ch == '&' && !quote) {
        --p;
        break;
      }
      if (ch == '$' && *p == '!' && quote != '\'' && job_pid()) {
        /* Expand the pid in a separate argv slot, never grow words. */
        *out++ = ch;
        *out++ = *p++;
        continue;
      }
#endif
      if (quote && ch == quote)
        quote = 0;
      else if (!quote && (ch == '\'' || ch == '"'))
        quote = ch;
      else if (ch == '\\' && quote != '\'') {
        if (!*p)
          return NULL;
        if (!quote || strchr("\\\"`$", *p))
          *out++ = *p++;
        else
          *out++ = ch;
      } else {
        if ((!quote && strchr(";&()\n", ch)) ||
            (quote != '\'' && strchr("$`", ch)))
          return NULL;
        *out++ = ch;
      }
    }
    if (quote)
      return NULL;
    *out++ = 0;
  }
  return (redirect != -1 || !c->argc) ? NULL : p;
}

int execute(Command *c) {
  char **v = c->args;
  if (!strcmp(*v, "env")) {
    ++v;
    if (*v && !strcmp(*v, "-i"))
      ++v;
  }
  environment = v;
  while (*v && strchr(*v, '='))
    ++v;
  int status = 127;
#ifdef FONTUI_JOBS
  if (*v && !strcmp(*v, "kill") && v[1] && !strcmp(v[1], "-INT") && v[2] &&
      !v[3]) {
    char *end;
    long pid = strtol(v[2], &end, 10);
    status = (*end || pid <= 0) ? 2 : job_signal(pid);
  } else if (*v && !strcmp(*v, "sleep") && v[1] && !v[2]) {
    char *end;
    long seconds = strtol(v[1], &end, 10);
    status = (*end || seconds < 0 || seconds > 60) ? 2 : job_sleep(seconds);
  } else
#endif
      if (*v && !strcmp(*v, "echo")) {
    for (char **s = v + 1; *s; s++) {
      if (s > v + 1)
        fputc(' ', stdout);
#ifdef FONTUI_JOBS
      if (job_pid() && !strcmp(*s, "$!"))
        fprintf(stdout, "%d", job_pid());
      else
#endif
        fputs(*s, stdout);
    }
    status = fputc('\n', stdout) == EOF ? 1 : 0;
  } else if (*v && !strcmp(*v, "lua")) {
#ifdef FONTUI_JOBS
    if (job_pid()) {
      environment = NULL;
      return 126;
    }
#endif
#ifdef FONTUI_INTERNAL
    Memcontrol saved = l_memcontrol;
    l_memcontrol = (Memcontrol){.countlimit = ~0UL};
#endif
    child = 1;
    status = setjmp(leave) ? exit_status : lua_cli(c->argc - (v - c->args), v);
    child = 0;
#ifdef FONTUI_INTERNAL
    l_memcontrol = saved;
#endif
  }
  environment = NULL;
  return status;
}

int __wrap_system(const char *command) {
  if (environment) {
    errno = ENOSYS;
    return command ? -1 : 0;
  }
  if (!command)
    return 1;
  char *words = malloc(strlen(command) + 1);
  if (!words)
    return -1;
  fflush(NULL);
  FILE *parent[3], *input = NULL;
  memcpy(parent, streams, sizeof parent);
  const char *p = command;
  int status = 0;
  do {
    Command c = {0};
    p = parse(p, words, &c);
    if (!p || *p == '&' || (input && c.path[0]) || (*p && c.path[1])) {
      status = 2;
      break;
    }
    FILE *next = *p ? tmpfile() : NULL;
    FILE *opened[3] = {input, next, NULL};
    status = (*p && !next) ? 1 : 0;
    for (int i = 0; i < 3; i++) {
      if (c.path[i] && !(opened[i] = fopen(c.path[i], i ? "w" : "r")))
        status = 1;
      if (opened[i])
        streams[i] = opened[i];
    }
    if (c.join)
      stderr = stdout;
    if (!status)
      status = execute(&c);
    fflush(NULL);
    debugprint1("command exit", status);
    memcpy(streams, parent, sizeof parent);
    for (int i = 0; i < 3; i++)
      if (opened[i] && opened[i] != next && fclose(opened[i]))
        status = 1;
    input = next;
    if (!next)
      break;
    rewind(input);
    ++p;
  } while (1);
  if (input)
    fclose(input);
  free(words);
  errno = 0; /* child errno does not escape through system */
  return status;
}
