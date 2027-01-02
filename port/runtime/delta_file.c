/* port/runtime/delta_file.c: what a .delta file makes of a map (delta_file.h).

   Start at delta_file_read. It gives the original's bytes, zeros past the original's end, and the mod's pieces over
   both. It trusts the contents, so delta_file_is_good must have looked at them first. */

#include "delta_file.h"

#if __has_include(<string.h>)
#include <string.h>
#else
#include "host_windows.h" /* the port is built for Windows without a C library's headers */
#endif

static const char delta_mark[] = "H2DELTA1";

enum { PIECE_IS_NEW, PIECE_IS_COPY };
struct delta_piece
{
	uint32_t place, length; /* in the changed map */
	uint32_t kind;
	uint32_t source;        /* where the bytes begin: in the .delta file, or in the original map for a copy */
};

uint32_t delta_file_map_count(const void *contents)
{
	return ((const struct delta_head *)contents)->map_count;
}

const struct delta_map_row *delta_file_map(const void *contents, uint32_t number)
{
	return (const struct delta_map_row *)((const char *)contents + sizeof(struct delta_head)) + number;
}

static const struct delta_piece *pieces_of(const void *contents, const struct delta_map_row *row)
{
	return (const struct delta_piece *)delta_file_map(contents, delta_file_map_count(contents)) + row->first_piece;
}

/* Returns 1 if each piece of a map lies behind the one before, inside the changed map, and has its bytes inside the
   file they come from. */
static int pieces_are_good(const struct delta_map_row *row, const struct delta_piece *pieces, size_t file_size)
{
	uint64_t end = 0;
	uint32_t i;
	for (i = 0; i < row->piece_count; i++)
	{
		const struct delta_piece *piece = &pieces[i];
		const uint64_t room = piece->kind == PIECE_IS_COPY ? row->old_length : file_size;
		if (piece->kind > PIECE_IS_COPY || !piece->length || piece->place < end ||
			(uint64_t)piece->source + piece->length > room)
			return 0;
		end = (uint64_t)piece->place + piece->length;
	}
	return end <= row->new_length;
}

int delta_file_is_good(const void *contents, size_t size)
{
	const struct delta_head *head = contents;
	size_t pieces_fit;
	uint32_t i;
	if (size < sizeof(*head) || memcmp(head->mark, delta_mark, sizeof(head->mark)) != 0 ||
		head->map_count > (size - sizeof(*head)) / sizeof(struct delta_map_row))
		return 0;
	pieces_fit = (size - sizeof(*head) - head->map_count * sizeof(struct delta_map_row)) / sizeof(struct delta_piece);
	for (i = 0; i < head->map_count; i++)
	{
		const struct delta_map_row *row = delta_file_map(contents, i);
		if (row->name[sizeof(row->name) - 1] || row->first_piece > pieces_fit ||
			row->piece_count > pieces_fit - row->first_piece || !pieces_are_good(row, pieces_of(contents, row), size))
			return 0;
	}
	return 1;
}

/* the number of the first piece that ends after a place, or the count of pieces if none does */
static uint32_t piece_after(const struct delta_map_row *row, const struct delta_piece *pieces, uint64_t place)
{
	uint32_t low = 0, high = row->piece_count;
	while (low < high)
	{
		const uint32_t middle = low + (high - low) / 2;
		if ((uint64_t)pieces[middle].place + pieces[middle].length > place)
			high = middle;
		else
			low = middle + 1;
	}
	return low;
}

long delta_file_read(const void *contents, const struct delta_map_row *row, delta_read_original read_original,
	void *original, uint64_t place, void *bytes, size_t size)
{
	const struct delta_piece *pieces = pieces_of(contents, row);
	char *const to = bytes;
	size_t from_original = 0;
	uint64_t end;
	uint32_t i;
	if (place >= row->new_length)
		return 0;
	if (row->new_length - place < size)
		size = (size_t)(row->new_length - place);
	end = place + size;
	if (place < row->old_length)
		from_original = end <= row->old_length ? size : (size_t)(row->old_length - place);
	if (from_original && !read_original(original, place, to, from_original))
		return -1;
	memset(to + from_original, 0, size - from_original);
	for (i = piece_after(row, pieces, place); i < row->piece_count && pieces[i].place < end; i++)
	{
		const struct delta_piece *piece = &pieces[i];
		const uint64_t first = piece->place > place ? piece->place : place;
		const uint64_t piece_end = (uint64_t)piece->place + piece->length, last = piece_end < end ? piece_end : end;
		const uint64_t source = piece->source + (first - piece->place);
		if (piece->kind == PIECE_IS_NEW)
			memcpy(to + (first - place), (const char *)contents + source, (size_t)(last - first));
		else if (!read_original(original, source, to + (first - place), (size_t)(last - first)))
			return -1;
	}
	return (long)size;
}
