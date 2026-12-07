CC      ?= gcc
CFLAGS  := -std=c11 -O2 -Wall -Wextra -Werror
QCC     ?= qcc
QFLAGS  := -Vgcc_ntox86_64 -std=c11 -O2 -Wall -Wextra

all: kev_trace_parser

kev_trace_parser: src/kev_trace_parser.c
	$(CC) $(CFLAGS) $< -o $@

qnx8: src/kev_trace_parser.c
	$(QCC) $(QFLAGS) $< -o kev_trace_parser_qnx8

clean:
	rm -f kev_trace_parser kev_trace_parser_qnx8
