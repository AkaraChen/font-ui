/* One background CLI per shape. Binaryen saves its Wasm call frames in
 * linear memory. The scheduler has no external clock, pid, or OS signals. */
#define _GNU_SOURCE
#include "command.h"
#include "lua.h"
#include <errno.h>
#include <fcntl.h>
#include <setjmp.h>
#include <signal.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>

typedef void (*Handler)(int);

static _Alignas(16) char frames[262144], stack[262144];
static struct {
  Command cmd;
  char *words;
  int pid, done, rc, pending, slices, shell_status;
  Handler sigint;
  FILE *pipe, *writer;
  char *bytes;
  size_t size, read;
  Fiber fiber;
  jmp_buf end;
#ifdef FONTUI_INTERNAL
  Memcontrol memory;
#endif
} job;
static int next_pid;
int running_job;
unsigned quantum;

int job_pid(void) { return job.pid; }

/* The linked CLI installs laction and resets SIGINT to the default
 * itself. No native signal handlers or host pids participate. */
Handler __wrap_signal(int sig, Handler handler) {
  if (sig != SIGINT)
    return SIG_ERR;
  if (!running_job)
    return SIG_DFL;
  Handler prev = job.sigint;
  job.sigint = handler;
  return prev;
}

_Noreturn void job_end(int status) {
  job.rc = status;
  longjmp(job.end, 1);
}

__attribute__((export_name("worker_main"))) int worker_main(void) {
  return setjmp(job.end) ? job.rc : lua_cli(job.cmd.argc, job.cmd.args);
}

static void resume(void) {
  if (job.done)
    return;
  FILE *parent = stdout;
  char **env = environment;
  static char *empty[] = {NULL};
  environment = empty;
  stdout = job.writer;
  running_job = child = 1;
  quantum = 4096;
#ifdef FONTUI_INTERNAL
  Memcontrol outer = l_memcontrol;
  l_memcontrol = job.memory;
#endif
  ++job.slices;
  int rc = drive_child(&job.fiber);
#ifdef FONTUI_INTERNAL
  job.memory = l_memcontrol;
  l_memcontrol = outer;
#endif
  running_job = child = 0;
  fflush(stdout);
  stdout = parent;
  environment = env;
  if (rc != -1) {
    job.done = 1;
    job.rc = rc;
    debugprint1("timeslices", job.slices);
    debugprint1("background exit", rc);
  }
}

void suspend_job(void) {
  pause_child(&job.fiber);
  if (job.pending) {
    job.pending = 0;
    if (job.sigint == SIG_DFL)
      job_end(128 + SIGINT);
    if (job.sigint != SIG_IGN)
      job.sigint(SIGINT);
  }
}

int job_signal(int pid) {
  if (!job.pid || job.done || job.pid != pid)
    return 1;
  job.pending = 1;
  debugprint1("interrupt", pid);
  resume();
  return 0;
}

int job_sleep(int seconds) {
  /* Virtual time. Give the worker 16 quanta per simulated second. */
  for (int n = 0; n < 16 * seconds && job.pid && !job.done; n++)
    resume();
  return 0;
}

static ssize_t receive(void *unused, char *buf, size_t count) {
  while (job.size == job.read && !job.done)
    resume();
  if (count > job.size - job.read)
    count = job.size - job.read;
  if (count)
    memcpy(buf, job.bytes + job.read, count);
  job.read += count;
  return count;
}

static void dispose(void) {
  if (job.writer)
    fclose(job.writer);
  if (job.pipe)
    fclose(job.pipe);
  free(job.words);
  free(job.bytes);
  memset(&job, 0, sizeof job);
}

/* A synchronous pipeline uses a private, unlinked file as its spool.
 * Complete a reader before returning it, and run a writer at pclose. */
static struct {
  FILE *pipe, *spool;
  char *command;
  int status, flags;
  size_t written;
} foreground;

/* File descriptors here belong only to the per-shape virtual pipe.
 * ltests.c uses the ordinary fileno / F_GETFL / F_SETFL sequence. */
int pipe_fileno(FILE *stream) {
  if (stream && stream == foreground.pipe)
    return 3;
  errno = EBADF;
  return -1;
}

int pipe_fcntl(int fd, int command, ...) {
  if (fd != 3 || !foreground.pipe) {
    errno = EBADF;
    return -1;
  }
  if (command == F_GETFL)
    return foreground.flags;
  if (command == F_SETFL) {
    va_list ap;
    va_start(ap, command);
    foreground.flags = va_arg(ap, int);
    va_end(ap);
    debugprint1("pipe nonblocking", !!(foreground.flags & O_NONBLOCK));
    return 0;
  }
  errno = EINVAL;
  return -1;
}

static ssize_t send_bytes(void *ptr, const char *bytes, size_t count) {
  size_t available = count;
  if (foreground.flags & O_NONBLOCK) {
    size_t capacity = 65536;
    size_t space =
        foreground.written < capacity ? capacity - foreground.written : 0;
    if (available > space)
      available = space;
  }
  size_t sent = fwrite(bytes, 1, available, foreground.spool);
  foreground.written += sent;
  if (available < count) {
    debugprint1("pipe short write", sent);
    errno = EAGAIN;
    if (!sent)
      return -1;
  }
  return sent;
}

static FILE *open_foreground(const char *command, int write) {
  FILE *pipe = tmpfile();
  if (!pipe)
    return NULL;
  if (write) {
    foreground.command = strdup(command);
    foreground.spool = pipe;
    pipe = fopencookie(NULL, "w", (cookie_io_functions_t){.write = send_bytes});
    if (!pipe || !foreground.command) {
      if (pipe)
        fclose(pipe);
      fclose(foreground.spool);
      free(foreground.command);
      memset(&foreground, 0, sizeof foreground);
      return NULL;
    }
    foreground.flags = O_WRONLY;
  } else {
    FILE *parent = stdout;
    stdout = pipe;
    foreground.status = system(command);
    stdout = parent;
    rewind(pipe);
  }
  foreground.pipe = pipe;
  return pipe;
}

FILE *job_open(const char *command, const char *mode) {
  if (child || job.pid || foreground.pipe) {
    errno = ENOSYS;
    return NULL;
  }
  job.words = malloc(strlen(command) + 1);
  if (!job.words)
    return NULL;
  const char *p = parse(command, job.words, &job.cmd);
  if (p && *p != '&') {
    dispose();
    return open_foreground(command, *mode == 'w');
  }
  if (!p || *mode != 'r' || strcmp(job.cmd.args[0], "lua") || job.cmd.path[0] ||
      job.cmd.path[1] || job.cmd.path[2] || job.cmd.join) {
    dispose();
    errno = ENOSYS;
    return NULL;
  }
  job.pid = ++next_pid;
  job.fiber = (Fiber){frames, frames + sizeof frames, stack + sizeof stack, 0};
#ifdef FONTUI_INTERNAL
  job.memory = (Memcontrol){.countlimit = ~0UL};
#endif
  job.writer = open_memstream(&job.bytes, &job.size);
  job.pipe = fopencookie(NULL, "r", (cookie_io_functions_t){.read = receive});
  if (!job.writer || !job.pipe) {
    dispose();
    return NULL;
  }
  FILE *parent = stdout;
  stdout = job.writer;
  job.shell_status = system(p + 1);
  stdout = parent;

  debugprint1("background pid", job.pid);
  resume();
  return job.pipe;
}

int job_close(FILE *pipe) {
  if (pipe && pipe == foreground.pipe) {
    int status = foreground.status;
    int error = fclose(pipe);
    if (foreground.command) {
      rewind(foreground.spool);
      FILE *parent = stdin;
      stdin = foreground.spool;
      status = system(foreground.command);
      stdin = parent;
      error |= fclose(foreground.spool);
      free(foreground.command);
    }
    memset(&foreground, 0, sizeof foreground);
    if (error)
      return -1;
    errno = 0;
    return status;
  }
  if (!job.pid || pipe != job.pipe) {
    errno = EBADF;
    return -1;
  }
  while (!job.done)
    resume();
  int status = job.shell_status;
  dispose();
  errno = 0;
  /* pclose returns the status of the foreground command after '&'. */
  return status;
}
