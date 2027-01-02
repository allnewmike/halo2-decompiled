/* port/runtime/delta_file.h: the form of a .delta file, and the changed map that it makes of an original
   (delta_file.c). tools/map_tags/delta.py writes the file and describes it.

   Plain C that knows nothing of the port or of the game, for 32 and 64 bits, so that a program other than the game can
   use it too. All numbers in the file are little-endian, as on every system that the port runs on. */
#ifndef PORT_RUNTIME_DELTA_FILE_H
#define PORT_RUNTIME_DELTA_FILE_H

#include <stddef.h>
#include <stdint.h>

struct delta_head
{
	char mark[8]; /* "H2DELTA1" */
	uint32_t map_count;
	uint32_t text_place, text_size; /* about the mod, for the tools */
};

/* The rows of the maps follow the head, and the pieces of all maps follow the rows. */
struct delta_map_row
{
	char name[32]; /* in small letters, filled up with zeros */
	uint32_t checksum, old_length; /* the original's */
	uint32_t new_length;
	uint32_t first_piece, piece_count;
};

/* Checks the whole contents of a .delta file, which begin at a multiple of 4. Returns 1 if the calls below may use
   them, or 0. */
int delta_file_is_good(const void *contents, size_t size);

/* Return how many maps good contents change, and one of their rows. */
uint32_t delta_file_map_count(const void *contents);
const struct delta_map_row *delta_file_map(const void *contents, uint32_t number);

/* Reads exactly SIZE bytes at a place of the original map. Returns 1, or 0 for a failure. */
typedef int (*delta_read_original)(void *original, uint64_t place, void *bytes, size_t size);

/* Reads up to SIZE bytes at a place of the changed map. ROW is one of the rows of CONTENTS. Returns how many were read,
   0 at the changed map's end, or -1 if the original cannot be read. */
long delta_file_read(const void *contents, const struct delta_map_row *row, delta_read_original read_original,
	void *original, uint64_t place, void *bytes, size_t size);

#endif
