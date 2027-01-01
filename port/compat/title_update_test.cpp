/* Test title_update.cpp on a made-up map: each value of the update, a map with nothing but missing tags, short lists,
   other kinds of maps and the setting turned off. Run port/compat/title_update_test.py. */

#include "base_definitions.h"
#include "damage.h"
#include "globals.h"
#include "level_definitions.h"
#include "map_types.h"
#include "multiplayer_globals.h"
#include "multiplayer_starting_weapons.h"
#include "object_tag_definitions.h"
#include "projectile_datum.h"
#include "teleporters.h"
#include "title_update.h"
#include "unit_request_ticks.h"
#include "weapon_definition.h"
#include <string.h>

extern "C" int printf(char const *format, ...);

enum
{
	k_weapon_count = 16,
	k_vehicle_count = 12,
	k_marker_count = 8,
	k_grenade_count = 2,

	/* the tags of the made-up map; the damage effects and projectiles of weapon i follow at + i */
	k_globals_tag = 0,
	k_vehicle_tag = 1,
	k_weapon_tags = 0x10,
	k_projectile_tags = 0x20,
	k_impact_tags = 0x30,
	k_blast_tags = 0x40,
	k_melee_tags = 0x50,
	k_grenade_tags = 0x60,
	k_grenade_blast_tags = 0x62,
	k_tag_count = 0x64,

	/* the upper bits of a tag index, which the game masks out */
	k_tag_salt = 0x7e570000,
	k_tag_bytes = 0x800
};

/* what every number of the made-up map is before the update */
#define k_disc_value 7.0f

static struct
{
	s_loaded_scenario scenario;
	s_scenario_level_data level_data;
	s_multiplayer_level_entry level;
	s_marker_entry markers[k_marker_count];
	s_tag_header_globals globals;
	s_unit_action_grenade grenades[k_grenade_count];
	s_multiplayer_globals_data multiplayer;
	s_tag_reference weapons[k_weapon_count];
	s_tag_reference vehicles[k_vehicle_count];
	s_weapon_barrel_definition barrels[k_weapon_count];
	byte tags[k_tag_count][k_tag_bytes];
} g_map, g_map_before;

static s_tag_instance g_instances[k_tag_count];
static long g_setting;
static int g_failures;

s_tag_instance *g_tag_instances = g_instances;
s_loaded_scenario *g_scenario = &g_map.scenario;
s_tag_header_globals *g_globals_tag = &g_map.globals;

extern "C" long __cdecl port_title_update(void)
{
	return g_setting;
}

static void check(char const *name, bool passed)
{
	if (!passed)
	{
		printf("FAIL: %s\n", name);
		g_failures++;
	}
}

static bool is_near(real value, real expected)
{
	real difference = value - expected;
	return difference < 0.00001f && difference > -0.00001f;
}

template <typename definition_type> static definition_type *tag(long index)
{
	return (definition_type *)g_map.tags[index];
}

static void fill_damage(long index)
{
	s_damage_definition *damage = tag<s_damage_definition>(index);
	damage->minimum_radius = damage->maximum_radius = k_disc_value;
	damage->minimum_damage = damage->damage_lower = damage->damage_upper = k_disc_value;
	damage->direct_rider_multiplier = damage->inner_rider_multiplier = damage->outer_rider_multiplier = k_disc_value;
}

static void fill_projectile(long index, long impact, long blast)
{
	s_projectile_definition *projectile = tag<s_projectile_definition>(index);
	projectile->impact_damage_index = impact | k_tag_salt;
	projectile->detonation_area_damage_index = blast | k_tag_salt;
	projectile->arming_seconds = projectile->minimum_fuse_time = projectile->maximum_fuse_time = k_disc_value;
}

static void place_marker(long index, short type, real x, real y, real z)
{
	g_map.markers[index].marker_type = type;
	g_map.markers[index].position.x = x;
	g_map.markers[index].position.y = y;
	g_map.markers[index].position.z = z;
}

/* Builds a multiplayer map in which every tag is present and turns the setting on. */
static void build_map(long map_id)
{
	memset(&g_map, 0, sizeof(g_map));
	g_setting = 1;
	for (long i = 0; i < k_tag_count; i++)
		g_instances[i].bytes = (decltype(g_instances[i].bytes))g_map.tags[i];

	g_map.scenario.type = _map_type_multiplayer;
	g_map.scenario.level_data_count = 1;
	g_map.scenario.level_data = &g_map.level_data;
	g_map.level_data.multiplayer_level_count = 1;
	g_map.level_data.multiplayer_levels = &g_map.level;
	g_map.level.map_id = map_id;
	g_map.scenario.marker_count = k_marker_count;
	g_map.scenario.marker_entries = g_map.markers;

	g_map.globals.multiplayer_globals_tag_index = k_globals_tag | k_tag_salt;
	g_map.globals.grenade_type_count = k_grenade_count;
	g_map.globals.action_grenades = g_map.grenades;
	s_multiplayer_globals *globals = tag<s_multiplayer_globals>(k_globals_tag);
	globals->runtime_count = 1;
	globals->data = &g_map.multiplayer;
	g_map.multiplayer.weapon_count = k_weapon_count;
	g_map.multiplayer.weapons = g_map.weapons;
	g_map.multiplayer.vehicle_reference_count = k_vehicle_count;
	g_map.multiplayer.vehicle_references = (s_multiplayer_vehicle_references *)g_map.vehicles;

	for (long i = 0; i < k_vehicle_count; i++)
		g_map.vehicles[i].tag_index = NONE;
	g_map.vehicles[7].tag_index = k_vehicle_tag | k_tag_salt;
	tag<s_object_definition>(k_vehicle_tag)->cull_radius = k_disc_value;

	for (long i = 0; i < k_weapon_count; i++)
	{
		g_map.weapons[i].tag_index = (k_weapon_tags + i) | k_tag_salt;
		s_weapon_definition *weapon = tag<s_weapon_definition>(k_weapon_tags + i);
		weapon->barrel_count = 1;
		weapon->barrels = &g_map.barrels[i];
		weapon->melee.entries[_melee_entry_first].damage.tag_index = (k_melee_tags + i) | k_tag_salt;
		g_map.barrels[i].spread_minimum = g_map.barrels[i].spread_maximum = k_disc_value;
		g_map.barrels[i].alternate_damage_scale = k_disc_value;
		g_map.barrels[i].projectile_definition_index = (k_projectile_tags + i) | k_tag_salt;
		fill_projectile(k_projectile_tags + i, k_impact_tags + i, k_blast_tags + i);
		fill_damage(k_impact_tags + i);
		fill_damage(k_blast_tags + i);
		fill_damage(k_melee_tags + i);
	}
	for (long i = 0; i < k_grenade_count; i++)
	{
		g_map.grenades[i].projectile_tag_index = (k_grenade_tags + i) | k_tag_salt;
		fill_projectile(k_grenade_tags + i, NONE, k_grenade_blast_tags + i);
		fill_damage(k_grenade_blast_tags + i);
	}
}

/* Runs the update. Returns whether any byte of the map changed. */
static bool apply()
{
	memcpy(&g_map_before, &g_map, sizeof(g_map));
	title_update_apply_to_map();
	for (size_t i = 0; i < sizeof(g_map); i++)
	{
		if (((byte *)&g_map)[i] != ((byte *)&g_map_before)[i])
			return true;
	}
	return false;
}

static bool damage_is(long index, real minimum, real damage)
{
	s_damage_definition *effect = tag<s_damage_definition>(index);
	return is_near(effect->minimum_damage, minimum) && is_near(effect->damage_lower, damage) && is_near(effect->damage_upper, damage);
}

static bool grenade_is(long index, real damage, real fuse)
{
	s_projectile_definition *grenade = tag<s_projectile_definition>(k_grenade_tags + index);
	s_damage_definition *blast = tag<s_damage_definition>(k_grenade_blast_tags + index);
	return damage_is(k_grenade_blast_tags + index, 50.0f, damage) && is_near(blast->minimum_radius, 0.5f)
		&& is_near(blast->maximum_radius, 1.75f) && is_near(blast->direct_rider_multiplier, 1.5f)
		&& is_near(blast->inner_rider_multiplier, 0.75f) && is_near(blast->outer_rider_multiplier, 0.75f)
		&& is_near(grenade->arming_seconds, 1.3f) && is_near(grenade->minimum_fuse_time, fuse)
		&& is_near(grenade->maximum_fuse_time, fuse);
}

/* Each value of the update, and that the other weapons keep theirs. The numbers are the weapons' places in the list. */
static void test_weapons()
{
	build_map(1);
	check("the update changes the map", apply());
	check("battle rifle spread", is_near(g_map.barrels[3].spread_minimum, 0.00174533f)
		&& is_near(g_map.barrels[3].spread_maximum, 0.00174533f));
	check("plasma rifle", is_near(g_map.barrels[7].alternate_damage_scale, 0.7f));
	check("magnum", damage_is(k_impact_tags + 0, 5.5f, 5.5f));
	check("SMG", damage_is(k_impact_tags + 1, k_disc_value, 4.625f));
	check("brute shot blast", damage_is(k_blast_tags + 12, 30.0f, 60.0f));
	check("SMG melee", damage_is(k_melee_tags + 1, 55.0f, 75.0f));
	check("rocket launcher melee", damage_is(k_melee_tags + 5, 55.0f, 90.0f));
	check("brute shot melee", damage_is(k_melee_tags + 12, 90.0f, 120.0f));
	check("frag grenade", grenade_is(0, 160.0f, k_disc_value));
	check("plasma grenade", grenade_is(1, 200.0f, 0.9f));
	check("vehicle", is_near(tag<s_object_definition>(k_vehicle_tag)->cull_radius, 0.5f));

	long impacts = 0, blasts = 0, melees = 0, spreads = 0, scales = 0;
	for (long i = 0; i < k_weapon_count; i++)
	{
		impacts += !damage_is(k_impact_tags + i, k_disc_value, k_disc_value);
		blasts += !damage_is(k_blast_tags + i, k_disc_value, k_disc_value);
		melees += !damage_is(k_melee_tags + i, k_disc_value, k_disc_value);
		spreads += !is_near(g_map.barrels[i].spread_minimum, k_disc_value);
		scales += !is_near(g_map.barrels[i].alternate_damage_scale, k_disc_value);
	}
	check("no other weapon changes", impacts == 2 && blasts == 1 && melees == 3 && spreads == 1 && scales == 1);
	check("a second run changes nothing more", !apply());
}

/* Maps that lack things. The test fails by crashing or by changing something. */
static void test_missing_things()
{
	build_map(1);
	for (long i = 0; i < k_weapon_count; i++)
		g_map.weapons[i].tag_index = NONE;
	g_map.vehicles[7].tag_index = NONE;
	g_map.grenades[0].projectile_tag_index = g_map.grenades[1].projectile_tag_index = NONE;
	check("no weapon, grenade or vehicle", !apply());

	build_map(1);
	g_map.multiplayer.weapon_count = 0;
	g_map.multiplayer.weapons = NULL;
	g_map.multiplayer.vehicle_reference_count = 7;
	g_map.globals.grenade_type_count = 0;
	g_map.globals.action_grenades = NULL;
	check("short lists", !apply());

	build_map(1);
	for (long i = 0; i < k_weapon_count; i++)
	{
		tag<s_weapon_definition>(k_weapon_tags + i)->barrel_count = 0;
		tag<s_weapon_definition>(k_weapon_tags + i)->barrels = NULL;
		tag<s_weapon_definition>(k_weapon_tags + i)->melee.entries[_melee_entry_first].damage.tag_index = NONE;
	}
	tag<s_projectile_definition>(k_grenade_tags)->detonation_area_damage_index = NONE;
	check("a frag grenade without a blast still gets its time", apply()
		&& is_near(tag<s_projectile_definition>(k_grenade_tags)->arming_seconds, 1.3f));
	check("the plasma grenade follows", grenade_is(1, 200.0f, 0.9f));

	build_map(1);
	for (long i = 0; i < k_weapon_count; i++)
	{
		g_map.barrels[i].projectile_definition_index = NONE;
		tag<s_projectile_definition>(k_projectile_tags + i)->impact_damage_index = NONE;
	}
	check("a barrel without a projectile", apply() && is_near(g_map.barrels[3].spread_minimum, 0.00174533f));

	build_map(1);
	for (long i = 0; i < k_weapon_count; i++)
	{
		tag<s_projectile_definition>(k_projectile_tags + i)->impact_damage_index = NONE;
		tag<s_projectile_definition>(k_projectile_tags + i)->detonation_area_damage_index = NONE;
	}
	check("a projectile without damage", apply() && is_near(g_map.barrels[3].spread_minimum, 0.00174533f));

	build_map(1);
	tag<s_multiplayer_globals>(k_globals_tag)->runtime_count = 0;
	tag<s_multiplayer_globals>(k_globals_tag)->data = NULL;
	check("empty multiplayer globals", !apply());

	build_map(1);
	g_map.globals.multiplayer_globals_tag_index = NONE;
	check("no multiplayer globals", !apply());
}

static void test_when_it_applies()
{
	build_map(1);
	g_setting = 0;
	check("nothing changes while the setting is off", !apply());

	static short const other_types[] = { _map_type_campaign, _map_type_main_menu };
	for (long i = 0; i < NUMBEROF(other_types); i++)
	{
		build_map(100);
		place_marker(5, _teleporter_marker_exit, 18.3941f, -0.0493806f, 0.15f);
		g_map.scenario.type = other_types[i];
		check("only multiplayer maps change", !apply());
	}
}

/* Builds a map with this ID in which nothing but a teleporter can change. */
static void build_teleporter_map(long map_id)
{
	build_map(map_id);
	g_map.globals.multiplayer_globals_tag_index = NONE;
}

static void test_teleporters()
{
	build_teleporter_map(100);
	place_marker(5, _teleporter_marker_exit, 18.394100189208984f, -0.049380600452423096f, 0.15f);
	place_marker(6, _teleporter_marker_exit, -16.442699432373047f, -0.06449659913778305f, 0.15f);
	check("map 100 changes", apply());
	check("map 100, first exit", is_near(g_map.markers[5].position.x, 19.1441f) && g_map.markers[5].position.z == 0.15f);
	check("map 100, second exit", is_near(g_map.markers[6].position.x, -17.1927f));
	check("a moved exit is not moved again", !apply());

	build_teleporter_map(1200);
	place_marker(2, _teleporter_marker_entrance, 54.93920135498047f, -186.85400390625f, -1.343609094619751f);
	place_marker(3, _teleporter_marker_entrance, 64.39219665527344f, -135.0f, -2.1597108840942383f);
	check("map 1200 changes", apply());
	check("map 1200, first entrance", is_near(g_map.markers[2].position.z, -1.443609f));
	check("map 1200, second entrance", is_near(g_map.markers[3].position.z, -2.259711f));

	build_teleporter_map(100);
	place_marker(5, _teleporter_marker_entrance, 18.3941f, -0.0493806f, 0.15f);
	place_marker(6, _teleporter_marker_exit, -16.4427f, -0.0344966f, 0.15f);
	check("another marker type and another place stay", !apply());

	build_teleporter_map(101);
	place_marker(5, _teleporter_marker_exit, 18.3941f, -0.0493806f, 0.15f);
	check("another map stays", !apply());

	build_teleporter_map(100);
	place_marker(5, _teleporter_marker_exit, 18.3941f, -0.0493806f, 0.15f);
	g_map.scenario.marker_count = 5;
	check("a marker past the end of the list stays", !apply());

	g_map.scenario.marker_count = k_marker_count;
	g_map.level_data.multiplayer_level_count = 0;
	g_map.level_data.multiplayer_levels = NULL;
	check("a map without a level entry", !apply());
	g_map.scenario.level_data_count = 0;
	g_map.scenario.level_data = NULL;
	check("a map without level data", !apply());
}

int main()
{
	test_weapons();
	test_missing_things();
	test_when_it_applies();
	test_teleporters();
	printf("title update: %s\n", g_failures ? "FAILED" : "in order");
	return g_failures != 0;
}
