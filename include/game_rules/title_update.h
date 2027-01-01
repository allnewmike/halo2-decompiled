/* What the game's last update for the console, 1.5, changes: the balance of the weapons and the places of some
   teleporters in a loaded multiplayer map, and some rules of play. Small changes stand in the functions that they
   change, behind port_title_update(). It exists only in the PC version. The setting HALO2_PORT_TITLE_UPDATE turns it
   on. */

#ifndef TITLE_UPDATE_H
#define TITLE_UPDATE_H

#if GAME_BUILD

struct s_event;

/* Returns 1 if the player asks for the update, or 0 for the game as on the disc. */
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

/* Returns true if the setting is on and the game is a multiplayer game, or false. Some changes of the update apply
   only then. */
bool __fastcall title_update_changes_multiplayer();

/* Returns true if the player's screen leaves out the text of this event and plays only its sound, or false if it shows
   both. The update does so for frequent events when several players share the screen. response_is_for_team says that the
   text is the one for the teammates of a player in the event. */
bool __fastcall title_update_hides_event_text(s_event const *event, bool response_is_for_team);

/* Returns true if the screen leaves out the messages that name each item a player takes, or false if it shows them. The
   update leaves them out when several players share the screen in a multiplayer game. */
bool __fastcall title_update_hides_item_messages();

/* Returns true if the setting is on, the game is a multiplayer game and a wall of the level stands between the biped
   and the item, so that the biped may not take it. A unit that is no biped and an object that is no item never count
   as blocked. */
bool __fastcall title_update_item_is_behind_wall(long unit_index, long item_index);

/* How far apart two objects may be, in world units, when the host of a network game does what another machine asks. */
#define k_updated_touch_reach 2.0f    /* to take a weapon, to hit in melee and to touch a device such as a door's switch */
#define k_updated_vehicle_reach 4.0f  /* to enter a vehicle or to turn it over */

/* Returns true if the setting is on and the centers of the two objects are farther apart than reach, so that the host
   must not do what another machine asks, or false if it may. Both objects must exist. */
bool __fastcall title_update_is_out_of_reach(long first_index, long second_index, real reach);

#endif

#endif
