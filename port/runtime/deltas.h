/* port/runtime/deltas.h: a mod over the player's maps. A .delta file holds what a mod changes in them
   (tools/map_tags/delta.py writes it and describes its form). HALO2_PORT_DELTA names the file. While the game reads a
   map on drive d:, it gets the changed map, and the player's own file stays as it is.

   C calls with no platform type. Any thread may call them. */
#ifndef PORT_RUNTIME_DELTAS_H
#define PORT_RUNTIME_DELTAS_H

#include <stddef.h>

#include "disc_files.h"

/* one map as a mod changes it */
struct port_delta_map;

/* Returns 1 if a mod is set, or 0 for the maps as they are. */
int port_delta_is_set(void);

/* Returns what the mod changes in the map that the game opens as PATH, a console path, and that FILE has open. Returns
   NULL if there is no mod, if it leaves this map alone, or if it cannot be used, which the log then says. Reads the
   .delta file again if it has changed since. The caller gives the result back with port_delta_done. It stays as it is
   until then, whatever happens to the .delta file. */
const struct port_delta_map *port_delta_of(const char *path, const struct port_disc_file *file);
void port_delta_done(const struct port_delta_map *map);

/* the changed map's length */
long long port_delta_length(const struct port_delta_map *map);

/* Reads up to SIZE bytes of the changed map at a place. FILE is the original, as for port_delta_of. Returns how many
   were read, 0 at the changed map's end, or -1 with errno set. */
long port_delta_read(const struct port_delta_map *map, const struct port_disc_file *file, long long place, void *bytes,
	size_t size);

#endif
