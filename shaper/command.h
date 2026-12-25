typedef struct {
  char *args[129], *path[3];
  int argc, join;
} Command;

extern char **environment;
const char *parse(const char *, char *, Command *);
int execute(Command *);
#ifdef FONTUI_JOBS
int job_signal(int pid);
int job_sleep(int seconds);
int job_pid(void);
#endif
_Noreturn void job_end(int);
