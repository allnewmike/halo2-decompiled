/* Test the changes of update 1.5 to network games, each with the setting on and off: what the host refuses because the
   player is too far away, how far a position may be off, the time limits, and a position that is sent again. The
   functions of the game that these call are replaced below. Run port/compat/title_update_test.py. */

#include "base_definitions.h"
#include "data_array.h"
#include "event_definitions.h"
#include "game_loop.h"
#include "globals.h"
#include "network_configuration_records.h"
#include "object_datum.h"
#include "object_kinds.h"
#include "replication_entity_channel.h"
#include "simulation_entity_create.h"
#include "simulation_entity_table.h"
#include "simulation_object_correction_choice.h"
#include "simulation_object_state.h"
#include "simulation_unit_events.h"
#include "simulation_view_records.h"
#include "simulation_world_and_updates.h"
#include "title_update.h"
#include "unit_object_type.h"
#include <string.h>

extern "C" int printf(char const *format, ...);

enum
{
	k_first_object = 0,
	k_second_object = 1,
	k_object_count = 2,
	k_object_bytes = 0x1000,
	k_entity = 3,
	k_other_entity = 4
};

static byte g_objects[k_object_count][k_object_bytes];
static s_object_header_datum g_headers[k_object_count];
static s_record_pool g_pool;
static s_current_game g_game;
static s_tag_header_globals g_globals;
static long g_setting, g_hits, g_sent_fields[k_entity_slot_count];
static bool g_has_changed;
static int g_failures;

s_record_pool *g_object_headers = &g_pool;
s_current_game *g_current_game = &g_game;
s_tag_header_globals *g_globals_tag = &g_globals;
short g_surface_material_none = NONE;
s_simulation_world *g_simulation_shared_game;

void network_configuration_set_defaults();

extern "C" long __cdecl port_title_update(void)
{
	return g_setting;
}

long __fastcall simulation_entity_get_object(long entity_index)
{
	return entity_index;
}

void *__fastcall cache_tag_get_in_group(long group_tag, long tag_index)
{
	return &g_globals;
}

void __stdcall unit_apply_melee_damage(long unit_index, long definition_index, s_unit_melee_hit const *hit)
{
	g_hits++;
}

bool __fastcall biped_skips_steering(long object_index)
{
	return false;
}

real __fastcall distance_sq3f(point3f const *first, point3f const *second)
{
	real x = second->x - first->x, y = second->y - first->y, z = second->z - first->z;
	return x * x + y * y + z * z;
}

void __fastcall replication_table_mark(s_replication_entity_table *table, long handle, dword mask)
{
	g_sent_fields[handle & k_entity_index_mask] |= mask;
}

static void check(char const *name, bool passed)
{
	if (!passed)
	{
		printf("FAIL: %s\n", name);
		g_failures++;
	}
}

/* Builds two objects of these kinds, this far apart. */
static void build(long setting, byte first_kind, byte second_kind, real distance)
{
	byte kinds[k_object_count] = { first_kind, second_kind };
	memset(g_objects, 0, sizeof(g_objects));
	g_setting = setting;
	g_pool.data = (byte *)g_headers;
	for (long i = 0; i < k_object_count; i++)
	{
		s_object_common_datum *object = (s_object_common_datum *)g_objects[i];
		g_headers[i].object = object;
		g_headers[i].type = kinds[i];
		object->object_type = kinds[i];
		object->parent_index = NONE;
		object->bounds_center.y = i * distance;
	}
}

/* Returns true if the host applies a strike that another machine reports. */
static bool strike_lands(long setting, real distance)
{
	static s_simulation_event_settings room[8]; /* stands for the definition, which the function never reads */
	static long const entities[] = { k_first_object, k_second_object };
	s_unit_melee_damage_event_data event;
	memset(&event, 0, sizeof(event));
	event.breakable_index = NONE;
	event.material_index = NONE;
	build(setting, _object_kind_biped, _object_kind_biped, distance);
	g_hits = 0;
	((c_unit_melee_damage_event_definition *)room)->c_unit_melee_damage_event_definition::apply(
		NUMBEROF(entities), entities, sizeof(event), &event);
	return g_hits == 1;
}

static void test_reach()
{
	check("a strike in reach", strike_lands(1, 1.99f) && strike_lands(0, 1.99f));
	check("only the update refuses a strike from afar", !strike_lands(1, 2.01f) && strike_lands(0, 2.01f));

	build(1, _object_kind_biped, _object_kind_vehicle, 3.99f);
	check("a vehicle in reach", !title_update_is_out_of_reach(k_first_object, k_second_object, k_updated_vehicle_reach));
	build(1, _object_kind_biped, _object_kind_vehicle, 4.01f);
	check("a vehicle out of reach", title_update_is_out_of_reach(k_first_object, k_second_object, k_updated_vehicle_reach));
	build(0, _object_kind_biped, _object_kind_vehicle, 100.0f);
	check("no reach on the disc", !title_update_is_out_of_reach(k_first_object, k_second_object, k_updated_vehicle_reach));
}

/* Returns what is done with an object that is this far from where the other machine has it. */
static long choose_correction(long setting, byte kind, long motion_source, real error)
{
	build(setting, kind, kind, 0.0f);
	g_game.simulation_mode = _simulation_distributed_client;
	point3f position = { error, 0.0f, 0.0f };
	return simulation_object_choose_correction(k_first_object, motion_source, &position);
}

static void test_corrections()
{
	/* the largest error that a machine lets pass, on the disc and in the update */
	static struct
	{
		byte kind;
		long motion_source;
		real limits[2];
		long choice_within;
		long choice_beyond;
	} const cases[] =
	{
		{ _object_kind_biped, _motion_for_local_unit, { 3.0f, 2.5f }, _correction_ignore, _correction_move_at_once },
		{ _object_kind_vehicle, _motion_for_local_unit, { 8.0f, 7.5f }, _correction_ignore, _correction_move_at_once },
		{ _object_kind_biped, _motion_from_controlling_player, { 2.0f, 3.0f }, _correction_move_at_once, _correction_ignore },
		{ _object_kind_vehicle, _motion_from_controlling_player, { 5.0f, 9.0f }, _correction_move_at_once, _correction_ignore }
	};
	for (long i = 0; i < (long)NUMBEROF(cases); i++)
	{
		for (long setting = 0; setting < 2; setting++)
		{
			real limit = cases[i].limits[setting];
			check("an error within the limit", choose_correction(setting, cases[i].kind, cases[i].motion_source,
				limit - 0.01f) == cases[i].choice_within);
			check("an error beyond the limit", choose_correction(setting, cases[i].kind, cases[i].motion_source,
				limit + 0.01f) == cases[i].choice_beyond);
		}
	}
}

static void test_time_limits()
{
	static byte disc[sizeof(g_network_configuration)];
	g_setting = 0;
	network_configuration_set_defaults();
	check("the disc's time limits", g_network_configuration.simulation_join_time == 60000 &&
		g_network_configuration.observer.receive_silence_time == 10000);
	memcpy(disc, &g_network_configuration, sizeof(disc));
	g_setting = 1;
	network_configuration_set_defaults();
	check("the update's time limits", g_network_configuration.simulation_join_time == 30000 &&
		g_network_configuration.observer.receive_silence_time == 4000);
	g_network_configuration.simulation_join_time = 60000;
	g_network_configuration.observer.receive_silence_time = 10000;
	check("no other setting changes", !memcmp(disc, &g_network_configuration, sizeof(disc)));
}

/* A kind of entity whose comparison with the game finds a change or none, as g_has_changed says. */
class c_test_entity_definition : public c_simulation_entity_definition
{
public:
	virtual bool collect_state_changes(void *entry, long *mask, long state_size, void *state)
	{
		if (!g_has_changed)
			*mask = 0;
		return true;
	}
};

static void test_resending()
{
	static c_test_entity_definition definition;
	static c_simulation_entity_database::s_definition_table definitions = { 1, { &definition } };
	static s_simulation_distribution distribution;
	static byte world_bytes[sizeof(c_simulation_world_state)];
	c_simulation_world_state *world = (c_simulation_world_state *)world_bytes;
	c_simulation_entity_database *table = &distribution.entity_store;
	s_replication_entity_table *slots = (s_replication_entity_table *)distribution.entity_table;

	g_simulation_shared_game = (decltype(g_simulation_shared_game))world;
	world->distribution = &distribution;
	world->role = _world_distributed_authority;
	table->slot_table = slots;
	table->definitions = &definitions;
	for (long i = 0; i < k_entity_slot_count; i++)
		table->entries[i].identifier = NONE;
	for (long i = k_entity; i <= k_other_entity; i++)
	{
		table->entries[i].identifier = i;
		table->entries[i].has_game_entity = true;
		slots->slots[i].is_locally_owned = true;
	}

	memset(g_sent_fields, 0, sizeof(g_sent_fields));
	g_has_changed = false;
	simulation_entity_resend_fields(k_entity, k_object_position_flag);
	simulation_entity_mark_changed(k_other_entity, k_object_position_flag);
	entry_table_flush_updates(table);
	check("a field that is sent again", g_sent_fields[k_entity] == k_object_position_flag);
	check("a field that has not changed", g_sent_fields[k_other_entity] == 0);

	memset(g_sent_fields, 0, sizeof(g_sent_fields));
	simulation_entity_mark_changed(k_entity, k_object_position_flag);
	entry_table_flush_updates(table);
	check("it is sent again only once", g_sent_fields[k_entity] == 0);

	g_has_changed = true;
	simulation_entity_resend_fields(k_entity, k_object_position_flag);
	simulation_entity_mark_changed(k_entity, k_object_dead_flag);
	entry_table_flush_updates(table);
	check("together with a changed field", g_sent_fields[k_entity] == (k_object_position_flag | k_object_dead_flag));

	memset(g_sent_fields, 0, sizeof(g_sent_fields));
	g_has_changed = false;
	slots->slots[k_entity].is_locally_owned = false;
	simulation_entity_resend_fields(k_entity, k_object_position_flag);
	slots->slots[k_entity].is_locally_owned = true;
	world->role = _world_distributed_client;
	simulation_entity_resend_fields(k_entity, k_object_position_flag);
	table->entries[k_entity].dirty_fields = k_object_position_flag;
	entry_table_flush_updates(table);
	check("only the host sends again, and only what is its own", g_sent_fields[k_entity] == 0);
}

int main()
{
	test_reach();
	test_corrections();
	test_time_limits();
	test_resending();
	printf("title update, network games: %s\n", g_failures ? "FAILED" : "in order");
	return g_failures != 0;
}
