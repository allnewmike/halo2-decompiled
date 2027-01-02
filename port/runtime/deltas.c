/* port/runtime/deltas.c: a mod over the player's maps (deltas.h).

   Start at port_delta_of, which files.c calls for each file on drive d:. It reads the .delta file, checks all of it
   once, and keeps it in memory. port_delta_read then gives the original's bytes with the mod's over them
   (delta_file.c). So the game copies a changed map to its hard disk as it copies any other, and nothing after that knows of the mod.

   A tool may write the .delta file again while the game runs. An open map keeps the one that it began with. */

#ifdef _WIN32
#include "host_windows.h" /* the same calls on Windows */
#else
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#endif

#include "delta_file.h"
#include "deltas.h"
#include "host_settings.h"

#define DELTA_SETTING "HALO2_PORT_DELTA"

/* the place of a map's own checksum in its header (s_cache_header, include/maps/map_tags_and_load_progress.h) */
#define MAP_CHECKSUM_PLACE 0x2d0

/* more than any mod needs, and little enough for the memory of a 32-bit program */
#define DELTA_MOST_BYTES 0x20000000ll

/* ---- the file in memory ---- */

struct delta;
struct port_delta_map
{
	struct delta *delta;
	const struct delta_map_row *row;
	int refused; /* the log has said that it was made for another version of the map */
};

struct delta
{
	int users; /* under delta_lock: the open files, and 1 while it is the newest */
	char *bytes;
	struct port_delta_map *maps; /* as many as the file has */
};

static pthread_mutex_t delta_lock = PTHREAD_MUTEX_INITIALIZER;
/* under the lock: the newest file's contents, or NULL if it is not there or damaged, and the name and the state by
   which to see that it has changed */
static struct delta *delta_newest;
static char *delta_name;
static struct port_disc_status delta_state;

int port_delta_is_set(void)
{
	return port_setting(DELTA_SETTING) != NULL;
}

/* One user less. Frees the contents after the last. The caller holds the lock. */
static void delta_drop(struct delta *delta)
{
	if (!delta || --delta->users)
		return;
	free(delta->bytes);
	free(delta->maps);
	free(delta);
}

/* Checks the contents and notes its maps. Returns 1, or 0 for no good .delta file or too little memory. */
static int delta_understand(struct delta *delta, size_t size)
{
	uint32_t i, count;
	if (!delta_file_is_good(delta->bytes, size))
		return 0;
	count = delta_file_map_count(delta->bytes);
	delta->maps = calloc(count ? count : 1, sizeof(*delta->maps));
	for (i = 0; delta->maps && i < count; i++)
	{
		delta->maps[i].delta = delta;
		delta->maps[i].row = delta_file_map(delta->bytes, i);
	}
	return delta->maps != NULL;
}

/* Reads a .delta file whole. Returns it with one user, or NULL if it cannot be used, with a line in the log. */
static struct delta *delta_load(const char *name)
{
	struct port_disc_file file;
	struct delta *delta = calloc(1, sizeof(*delta));
	const char *why = "cannot be read";
	if (delta && port_disc_open(name, &file) == 0)
	{
		const long long size = file.size;
		long long have = 0;
		if (size > 0 && size <= DELTA_MOST_BYTES)
			delta->bytes = malloc((size_t)size);
		while (delta->bytes && have < size)
		{
			const long now = port_disc_read(&file, have, delta->bytes + have, (size_t)(size - have));
			if (now < 0 && errno == EINTR)
				continue;
			if (now <= 0)
				break;
			have += now;
		}
		port_disc_close(&file);
		if (delta->bytes && have == size)
		{
			if (delta_understand(delta, (size_t)size))
			{
				delta->users = 1;
				fprintf(stderr, "port runtime: the mod %s is read: it changes %lu maps\n", name,
					(unsigned long)delta_file_map_count(delta->bytes));
				return delta;
			}
			why = "is damaged or is no .delta file";
		}
	}
	fprintf(stderr, "port runtime: the mod %s %s, so the maps stay as they are\n", name, why);
	if (delta)
	{
		free(delta->bytes);
		free(delta->maps);
		free(delta);
	}
	return NULL;
}

/* Brings delta_newest up to date with the setting and the file. The caller holds the lock. */
static void delta_refresh(void)
{
	const char *name = port_setting(DELTA_SETTING);
	struct port_disc_status state;
	const int is_same_name = name && delta_name && strcmp(name, delta_name) == 0;
	memset(&state, 0, sizeof(state));
	if (name && port_disc_look(name, &state) != 0)
		memset(&state, 0, sizeof(state));
	if (is_same_name && state.size == delta_state.size && state.seconds == delta_state.seconds &&
		state.nanoseconds == delta_state.nanoseconds)
		return;
	delta_drop(delta_newest);
	delta_newest = NULL;
	free(delta_name);
	delta_name = name ? strdup(name) : NULL;
	delta_state = state;
	if (name)
		delta_newest = delta_load(name);
}

/* ---- one map ---- */

/* Returns the start of the map's name in a console path such as d:\maps\lockout.map, and its length without the
   ending, or NULL for a path that names no map of the disc. */
static const char *map_name_in(const char *path, size_t *length)
{
	static const char folder[] = "d:\\maps\\", ending[] = ".map";
	const size_t before = sizeof(folder) - 1, after = sizeof(ending) - 1, all = strlen(path);
	if (all <= before + after || strncasecmp(path, folder, before) != 0 || strcasecmp(path + all - after, ending) != 0)
		return NULL;
	*length = all - before - after;
	return path + before;
}

/* Returns 1 if the open file is the map that the mod was made for. */
static int is_original(const struct delta_map_row *row, const struct port_disc_file *file)
{
	uint32_t checksum;
	return file->size == row->old_length &&
		port_disc_read(file, MAP_CHECKSUM_PLACE, &checksum, sizeof(checksum)) == (long)sizeof(checksum) &&
		checksum == row->checksum;
}

const struct port_delta_map *port_delta_of(const char *path, const struct port_disc_file *file)
{
	const struct port_delta_map *found = NULL;
	size_t length;
	const char *name = map_name_in(path, &length);
	uint32_t i;
	if (!name || (!port_delta_is_set() && !delta_name))
		return NULL;
	pthread_mutex_lock(&delta_lock);
	delta_refresh();
	for (i = 0; delta_newest && !found && i < delta_file_map_count(delta_newest->bytes); i++)
	{
		struct port_delta_map *map = &delta_newest->maps[i];
		if (strlen(map->row->name) != length || strncasecmp(map->row->name, name, length) != 0)
			continue;
		if (is_original(map->row, file))
		{
			map->delta->users++;
			found = map;
		}
		else if (!map->refused)
		{
			map->refused = 1;
			fprintf(stderr, "port runtime: the mod was made for another version of %s.map, so this map stays as it is\n",
				map->row->name);
		}
	}
	pthread_mutex_unlock(&delta_lock);
	return found;
}

void port_delta_done(const struct port_delta_map *map)
{
	if (!map)
		return;
	pthread_mutex_lock(&delta_lock);
	delta_drop(map->delta);
	pthread_mutex_unlock(&delta_lock);
}

long long port_delta_length(const struct port_delta_map *map)
{
	return map->row->new_length;
}

/* reads the original for delta_file_read: 1, or 0 with errno set */
static int original_read(void *original, uint64_t from, void *to, size_t size)
{
	const struct port_disc_file *file = original;
	long long place = (long long)from;
	char *bytes = to;
	while (size)
	{
		const long now = port_disc_read(file, place, bytes, size);
		if (now < 0 && errno == EINTR)
			continue;
		if (now <= 0)
		{
			if (now == 0)
				errno = EIO; /* the file has become shorter */
			return 0;
		}
		place += now;
		bytes += now;
		size -= (size_t)now;
	}
	return 1;
}

long port_delta_read(const struct port_delta_map *map, const struct port_disc_file *file, long long place, void *bytes,
	size_t size)
{
	struct port_disc_file original = *file;
	if (place < 0)
	{
		errno = EINVAL;
		return -1;
	}
	return delta_file_read(map->delta->bytes, map->row, original_read, &original, (uint64_t)place, bytes, size);
}
