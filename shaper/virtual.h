#ifndef FONTUI_VIRTUAL_H
#define FONTUI_VIRTUAL_H
#include <stdio.h>

extern int child;
void observe_assert(int returned);
void observe_chunk(int returned, const char *name);
extern FILE *streams[3];
int start_io(void);
void stop_io(void);
void output(const char *, size_t);
FILE *module_file(const char *);
FILE *archive_open(const char *);
int lua_cli(int argc, char **argv);
extern void debugprint(const char *);
extern void debugprint1(const char *, int);
#endif
