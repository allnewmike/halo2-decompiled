/* In the PC version a mod can change a map while the game runs. The game then copies that map from the disc again before
   it loads it. Nothing here is in the original game or in its matching build. */

#ifndef CHANGED_MAPS_H
#define CHANGED_MAPS_H

#if GAME_BUILD

#include "cache_file_record.h"
#include "cache_copy_requests.h"

/* Returns nonzero if the disc's map is no longer the one that was copied with this header. port/runtime/map_copies.c has
   it. In a program without the port a map never changes. */
#ifdef PORT_CHANGED_MAPS
extern "C" int __cdecl port_map_copy_is_old(void const *header) PORT_C_LABEL("port_map_copy_is_old");
#else
inline int port_map_copy_is_old(void const *) { return 0; }
#endif

/* Forgets the copy of a map if the map has changed since, so that the loader finds none and asks for a new copy. Call it
   while no map is loaded. */
inline void changed_map_forget_copy(char const *map_name)
{
	long slot = cache_file_find(map_name);

	if (slot != NONE && port_map_copy_is_old(&g_cache_file_table.files[slot].header))
		memset(&g_cache_file_table.files[slot].header, 0, sizeof(g_cache_file_table.files[slot].header));
}

#endif

#endif
