/* dbglog.h - an in-memory log the test harness reads from MAME
 * (tools/run_game.py), saved to DATA/U6.LOG at exit for real machines. */
#ifndef DBGLOG_H
#define DBGLOG_H

#define DBG_LOG_SIZE 4096

void dbg_log(char *fmt, ...);
void dbg_log_save(void);

#endif
