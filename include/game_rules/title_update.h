/* What the game's last update for the console, 1.5, changes in a loaded multiplayer map: the balance of the weapons
   and the places of some teleporters. It exists only in the PC version. The setting HALO2_PORT_TITLE_UPDATE turns it
   on. */

#ifndef TITLE_UPDATE_H
#define TITLE_UPDATE_H

#if GAME_BUILD

/* Returns 1 if the player asks for the values of the update, or 0 for those of the disc. */
#ifdef PORT_TITLE_UPDATE
extern "C" long __cdecl port_title_update(void) PORT_C_LABEL("port_title_update");
#else
inline long port_title_update(void)
{
	return 0;
}
#endif

/* Changes the tags of the loaded map in memory if the setting is on and the map is a multiplayer map. Call it once
   after each load of a map. The map's file stays as it is, so the next load starts from the disc's values. */
void __fastcall title_update_apply_to_map();

#endif

#endif
