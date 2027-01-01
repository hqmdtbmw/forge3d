CC ?= cc
CFLAGS ?= -O2 -Wall -Wextra -Werror -std=c11

v4l2_record: v4l2_record.c
	$(CC) $(CFLAGS) $< -o $@

.PHONY: clean
clean:
	rm -f v4l2_record
