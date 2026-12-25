// Redirect Lua's standard C streams, including its REPL and diagnostics.
#include "virtual.h"
#undef stdin
#undef stdout
#undef stderr
#define stdin streams[0]
#define stdout streams[1]
#define stderr streams[2]
#ifdef FONTUI_C99
#include "ltests-c99.h"
#elif defined(FONTUI_INTERNAL)
#include "ltests.h"
#endif
#ifdef FONTUI_JOBS
#include "radix.h"
typedef struct {
  void *cursor, *limit, *sp;
  unsigned resume;
} Fiber;
extern int drive_child(Fiber *);
extern void pause_child(Fiber *);
extern int drive_root(Fiber *);
extern unsigned root_steps, slice;
extern Fiber main_fiber;
void observe_sample(const char *file, int line);
extern int running_job;
extern unsigned quantum;
void suspend_job(void);
#define scheduler_tick()                                                       \
  do {                                                                         \
    if (running_job && !--quantum)                                             \
      suspend_job();                                                           \
  } while (0)
FILE *job_open(const char *, const char *);
int job_close(FILE *);
#define l_popen(L, c, m) job_open((c), (m))
#define l_pclose(L, f) job_close(f)
/* Negative values represent termination signals from our process model. */
#define l_inspectstat(stat, what)                                              \
  do {                                                                         \
    if ((stat) < 0) {                                                          \
      (stat) = -(stat);                                                        \
      (what) = "signal";                                                       \
    }                                                                          \
  } while (0)
int list_files(FILE *out);
void origins_reset(void);
void origins_free(const void *);
void origins_file(lua_State *, const char *);
const void *origins_function(lua_State *);
void origins_dump(lua_State *, const void *);
void origins_load(lua_State *);
const char *origins_name(const void *, const char *);
extern unsigned c_budget;
#define work_tick()                                                            \
  do {                                                                         \
    if (!child && slice && !--c_budget)                                        \
      pause_child(&main_fiber);                                                \
  } while (0)
#else
#define origins_name(p, fallback) (fallback)
#endif
