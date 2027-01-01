// @flags /O2 /arch:SSE /Gr
/* The changes that the console's update 1.5 makes to each multiplayer map in memory. The update brought no new map
   files. Its program writes other values over some of a map's tags right after the load, and this file does the same.
   The numbers are the update's, read from its program (docs/title_update_1_5/README.md).
   Start at title_update_apply_to_map. */

#if GAME_BUILD

#include "base_definitions.h"
#include "title_update.h"
#include "damage.h"
#include "globals.h"
#include "level_definitions.h"
#include "map_types.h"
#include "multiplayer_globals.h"
#include "multiplayer_starting_weapons.h"
#include "object_tag_definitions.h"
#include "projectile_datum.h"
#include "teleporters.h"
#include "unit_request_ticks.h"
#include "weapon_definition.h"

enum
{
	/* the two grenades of the globals tag, in its order */
	k_first_grenade = 0,
	k_second_grenade = 1,

	/* the entry of the multiplayer globals' list of vehicles whose cull radius changes */
	k_resized_vehicle = 7
};

/* A teleporter end that the update moves. It moves only if it still stands at the disc's place. */
struct s_moved_teleporter
{
	long map_id;
	long marker_index;
	short marker_type;
	point3f disc_position;
	vector3f movement;
};

static s_moved_teleporter const g_moved_teleporters[] =
{
	{ 100, 5, _teleporter_marker_exit, { 18.3941f, -0.0493806f, 0.15f }, { 0.75f, 0.0f, 0.0f } },
	{ 100, 6, _teleporter_marker_exit, { -16.4427f, -0.0644966f, 0.15f }, { -0.75f, 0.0f, 0.0f } },
	{ 1200, 2, _teleporter_marker_entrance, { 54.9392f, -186.854f, -1.343609f }, { 0.0f, 0.0f, -0.1f } },
	{ 1200, 3, _teleporter_marker_entrance, { 64.3922f, -135.0f, -2.159711f }, { 0.0f, 0.0f, -0.1f } }
};

/* the square of the distance within which a teleporter end counts as standing at the disc's place */
#define k_teleporter_tolerance_squared 0.0001f

/* Returns the tag's data as a definition of the wanted type, or null without a tag. */
template <typename definition_type> static definition_type *get_definition(long tag_index)
{
	return tag_index == NONE ? NULL : (definition_type *)g_tag_instances[tag_index & k_tag_index_mask].bytes;
}

/* Sets what a hit takes at the least, and the bounds of the damage of a full hit. Does nothing without a tag. */
static void set_damage(long damage_index, real minimum_damage, real damage_lower, real damage_upper)
{
	s_damage_definition *damage = get_definition<s_damage_definition>(damage_index);
	if (damage)
	{
		damage->minimum_damage = minimum_damage;
		damage->damage_lower = damage_lower;
		damage->damage_upper = damage_upper;
	}
}

/* Sets the damage of the weapon's first melee strike. */
static void set_melee_damage(s_weapon_definition *weapon, real minimum_damage, real damage)
{
	if (weapon)
		set_damage(weapon->melee.entries[_melee_entry_first].damage.tag_index, minimum_damage, damage, damage);
}

/* Returns the first barrel of the weapon, or null if there is no weapon or it has no barrel. */
static s_weapon_barrel_definition *get_first_barrel(s_weapon_definition *weapon)
{
	return weapon && weapon->barrel_count > 0 ? weapon->barrels : NULL;
}

/* Returns what the weapon's first barrel fires, or null. */
static s_projectile_definition *get_projectile(s_weapon_definition *weapon)
{
	s_weapon_barrel_definition *barrel = get_first_barrel(weapon);
	return barrel ? get_definition<s_projectile_definition>(barrel->projectile_definition_index) : NULL;
}

/* Returns the weapon at a place in the list of the multiplayer globals (_listed_weapon_...), or null. */
static s_weapon_definition *get_listed_weapon(s_multiplayer_globals_data const *multiplayer, long listed_index)
{
	return listed_index < multiplayer->weapon_count ?
		get_definition<s_weapon_definition>(multiplayer->weapons[listed_index].tag_index) : NULL;
}

/* Gives a grenade the update's blast and the time until it is armed. Returns the grenade, or null. */
static s_projectile_definition *change_grenade(long grenade_index, real damage)
{
	s_projectile_definition *grenade = grenade_index < g_globals_tag->grenade_type_count ?
		get_definition<s_projectile_definition>(g_globals_tag->action_grenades[grenade_index].projectile_tag_index) : NULL;
	if (grenade)
	{
		s_damage_definition *blast = get_definition<s_damage_definition>(grenade->detonation_area_damage_index);
		if (blast)
		{
			blast->minimum_radius = 0.5f;
			blast->maximum_radius = 1.75f;
			blast->direct_rider_multiplier = 1.5f;
			blast->inner_rider_multiplier = 0.75f;
			blast->outer_rider_multiplier = 0.75f;
		}
		set_damage(grenade->detonation_area_damage_index, 50.0f, damage, damage);
		grenade->arming_seconds = 1.3f;
	}
	return grenade;
}

/* Gives the map's weapons, grenades and one vehicle the values of the update. */
static void change_weapons(s_multiplayer_globals_data const *multiplayer)
{
	s_weapon_definition *magnum = get_listed_weapon(multiplayer, _listed_weapon_pistol);
	s_weapon_definition *submachine_gun = get_listed_weapon(multiplayer, _listed_weapon_slot_1);
	s_weapon_definition *battle_rifle = get_listed_weapon(multiplayer, _listed_weapon_battle_rifle);
	s_weapon_definition *rocket_launcher = get_listed_weapon(multiplayer, _listed_weapon_rocket_launcher);
	s_weapon_definition *plasma_rifle = get_listed_weapon(multiplayer, _listed_weapon_slot_7);
	s_weapon_definition *brute_shot = get_listed_weapon(multiplayer, _listed_weapon_brute);

	s_weapon_barrel_definition *barrel = get_first_barrel(battle_rifle);
	if (barrel)
	{
		barrel->spread_minimum = 0.00174532924f; /* a tenth of a degree */
		barrel->spread_maximum = 0.00174532924f;
	}
	barrel = get_first_barrel(plasma_rifle);
	if (barrel)
		barrel->alternate_damage_scale = 0.7f;

	set_melee_damage(brute_shot, 90.0f, 120.0f);
	set_melee_damage(rocket_launcher, 55.0f, 90.0f);
	set_melee_damage(submachine_gun, 55.0f, 75.0f);

	s_projectile_definition *projectile = get_projectile(magnum);
	if (projectile)
		set_damage(projectile->impact_damage_index, 5.5f, 5.5f, 5.5f);
	projectile = get_projectile(submachine_gun);
	if (projectile)
	{
		// The least damage of these bullets stays the disc's.
		s_damage_definition *damage = get_definition<s_damage_definition>(projectile->impact_damage_index);
		if (damage)
		{
			damage->damage_lower = 4.625f;
			damage->damage_upper = 4.625f;
		}
	}
	projectile = get_projectile(brute_shot);
	if (projectile)
		set_damage(projectile->detonation_area_damage_index, 30.0f, 60.0f, 60.0f);

	change_grenade(k_first_grenade, 160.0f);
	s_projectile_definition *grenade = change_grenade(k_second_grenade, 200.0f);
	if (grenade)
	{
		grenade->minimum_fuse_time = 0.9f;
		grenade->maximum_fuse_time = 0.9f;
	}

	s_tag_reference const *vehicles = (s_tag_reference const *)multiplayer->vehicle_references;
	s_object_definition *vehicle = k_resized_vehicle < multiplayer->vehicle_reference_count ?
		get_definition<s_object_definition>(vehicles[k_resized_vehicle].tag_index) : NULL;
	if (vehicle)
		vehicle->cull_radius = 0.5f;
}

/* Moves the teleporter ends of the loaded map that stand in g_moved_teleporters. */
static void move_teleporters()
{
	if (g_scenario->level_data_count <= 0 || g_scenario->level_data->multiplayer_level_count <= 0)
		return;
	long map_id = g_scenario->level_data->multiplayer_levels->map_id;
	for (long i = 0; i < NUMBEROF(g_moved_teleporters); i++)
	{
		s_moved_teleporter const *moved = &g_moved_teleporters[i];
		if (moved->map_id != map_id || moved->marker_index >= g_scenario->marker_count)
			continue;
		s_marker_entry *marker = &g_scenario->marker_entries[moved->marker_index];
		real x = moved->disc_position.x - marker->position.x;
		real y = moved->disc_position.y - marker->position.y;
		real z = moved->disc_position.z - marker->position.z;
		if (marker->marker_type == moved->marker_type && x * x + y * y + z * z < k_teleporter_tolerance_squared)
		{
			marker->position.x += moved->movement.i;
			marker->position.y += moved->movement.j;
			marker->position.z += moved->movement.k;
		}
	}
}

void __fastcall title_update_apply_to_map()
{
	if (!port_title_update() || g_scenario->type != _map_type_multiplayer)
		return;
	move_teleporters();
	s_multiplayer_globals *globals = get_definition<s_multiplayer_globals>(g_globals_tag->multiplayer_globals_tag_index);
	if (globals && globals->runtime_count > 0)
		change_weapons(globals->data);
}

#endif
