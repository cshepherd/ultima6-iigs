/* dbglog.c - the in-memory log (dbglog.h). Lines are '\n'-terminated and
 * start with the 60 Hz tick count; when the buffer is full, later lines
 * are counted but dropped. */
#include <stdarg.h>
#include "dbglog.h"
#include "iigs_tool.h"
#include "pfile.h"

int vsprintf(char *buf, char *fmt, char *ap);
int sprintf(char *buf, char *fmt, ...);

char dbg_log_buf[DBG_LOG_SIZE];
unsigned short dbg_log_len;
unsigned short dbg_log_lines;

void dbg_log(char *fmt, ...)
{
    char line[200];
    va_list ap;
    unsigned short i, n;
    unsigned long t = 0;

    mt_get_tick(&t);
    n = (unsigned short)sprintf(line, "%5lu ", t);
    va_start(ap, fmt);
    vsprintf(line + n, fmt, ap);
    va_end(ap);
    dbg_log_lines++;
    for (i = 0; line[i] && dbg_log_len < DBG_LOG_SIZE - 1; i++)
        dbg_log_buf[dbg_log_len++] = line[i];
    if (dbg_log_len < DBG_LOG_SIZE - 1)
        dbg_log_buf[dbg_log_len++] = '\n';
}

void dbg_log_save(void)
{
    int fd = pf_open("DATA/U6.LOG", PF_WRITE);

    if (fd < 0)
        return;
    pf_write(fd, dbg_log_buf, dbg_log_len);
    pf_close(fd);
}
