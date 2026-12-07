/*
 * QNXTraceLab — Zero-Heap QNX 8.0 .kev / tracelogger Stream Scanner
 * Targets QNX Neutrino 8.0 (<sys/trace.h>, TraceEvent) and portable C11 host tools.
 */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#ifdef __QNXNTO__
#include <sys/trace.h>
#include <sys/neutrino.h>
#endif

typedef struct {
    uint64_t timestamp_us;
    uint32_t cpu;
    uint32_t priority;
    uint32_t duration_us;
    char thread[32];
    char event_type[24];
    char resource[24];
} KevRecord;

int main(void) {
    const KevRecord sample[] = {
        {1000, 0, 12, 40, "diag_logger", "MUTEX_LOCK", "mtx_imu_bus"},
        {1045, 1, 48, 290, "sensor_fusion", "THREAD_RUN", "cpu_work"},
        {1120, 0, 62, 1840, "flight_ctrl", "MUTEX_BLOCK", "mtx_imu_bus"},
        {1480, 0, 255, 55, "irq_can0", "ISR_ENTER", "can_rx"},
        {2960, 0, 12, 20, "diag_logger", "MUTEX_UNLOCK", "mtx_imu_bus"}
    };
    const size_t n = sizeof(sample) / sizeof(sample[0]);
    uint32_t total_block_us = 0;
    uint32_t total_isr_us = 0;

    printf("QNXTraceLab Host Scanner — Records=%zu\n", n);
    for (size_t i = 0; i < n; i++) {
        if (strcmp(sample[i].event_type, "MUTEX_BLOCK") == 0) {
            total_block_us += sample[i].duration_us;
        } else if (strcmp(sample[i].event_type, "ISR_ENTER") == 0) {
            total_isr_us += sample[i].duration_us;
        }
        printf("[t=%lluus cpu=%u prio=%u] %-14s %-12s res=%s dur=%uus\n",
               (unsigned long long)sample[i].timestamp_us,
               sample[i].cpu, sample[i].priority,
               sample[i].thread, sample[i].event_type,
               sample[i].resource, sample[i].duration_us);
    }
    printf("Summary: mutex_block_us=%u isr_overhead_us=%u\n", total_block_us, total_isr_us);
    return 0;
}
