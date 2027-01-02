/* Test the small changes of update 1.5 that stand in the functions of unit_actions.cpp and
   biped_lunge_and_ragdoll.cpp, each with the setting on and off. The functions of the game that these call are
   replaced below. Run port/compat/title_update_test.py. */

#include "base_definitions.h"
#include "biped_lunge_and_ragdoll.h"
#include "character_physics_records.h"
#include "data_array.h"
#include "globals.h"
#include "object_kinds.h"
#include "string_handles.h"
#include "title_update.h"
#include "unit_actions.h"
#include "unit_record.h"
#include "unit_request_dispatch.h"
#include "unit_request_ticks.h"
#include "unit_requests.h"
#include "weapon_definition.h"
#include "weapons.h"
#include <string.h>

extern "C" int printf(char const *format, ...);

void __stdcall unit_action_draw_weapon(long unit_index, long animation_mode, bool immediate, bool silent, bool primary);
struct s_biped_lunge_state;
void biped_lunge_step(s_biped_lunge_state *state, bool has_target, vector3f *target_velocity, point3f *target_position,
	s_biped_physics_move *output, real target_distance, vector3f *facing, vector3f *velocity, point3f *position);

enum
{
	k_unit = 1,
	k_weapon = 2,
	k_object_count = 3,
	k_object_bytes = 0x1000,
	k_actions_offset = 0x800,
	k_weapon_slot = 0
};

static byte g_objects[k_object_count][k_object_bytes];
static s_object_header_datum g_headers[k_object_count];
static s_record_pool g_pool;
static s_tag_instance g_instances[1];
static byte g_weapon_tag[0x1000];
static s_game_time_globals g_time;
static long g_setting;
static int g_failures, g_zoom_cancels, g_exit_updates;
static void *g_melee_goes_ahead[5]; /* what __builtin_setjmp needs */
static bool g_leave_at_zoom_cancel;

s_record_pool *g_object_headers = &g_pool;
s_tag_instance *g_tag_instances = g_instances;
s_game_time_globals *g_game_time_globals = &g_time;
s_unit_request_definition *g_unit_request_definition_table[k_unit_request_count];
static s_unit_request_definition g_empty_definition; /* a request without handlers */
static vector3f g_zero;
vector3f *g_real_math_zero_vector3d = &g_zero;

extern "C" long __cdecl port_title_update(void)
{
	return g_setting;
}

/* Stands for a multiplayer game whenever the setting is on. title_update_test.cpp tests the real one. */
bool __fastcall title_update_changes_multiplayer()
{
	return g_setting != 0;
}

void __fastcall unit_zoom_cancel(long unit_index, bool keep_weapon_zoom)
{
	g_zoom_cancels++;
	if (g_leave_at_zoom_cancel)
		__builtin_longjmp(g_melee_goes_ahead, 1);
}

bool __fastcall unit_request_dispatch(long unit_index, s_unit_request *request)
{
	return true;
}

bool __fastcall unit_animation_get_current_names(long unit_index, long *mode, long *action)
{
	g_exit_updates++;
	*action = _animation_exit; /* The exit already plays, so nothing starts it again. */
	return true;
}

byte __fastcall unit_animation_supports_weapon(long unit_index, long mode, long weapon_class, long weapon_type)
{
	return true;
}

bool __fastcall unit_animation_set_weapon(long unit_index, long weapon_type, long weapon_class, bool primary)
{
	return true;
}

void __stdcall unit_attach_weapon_to_hand(long weapon_index, long unit_index, long secondary)
{
}

bool __fastcall unit_weapon_is_awaiting_recovery(long unit_index, long hand)
{
	return false;
}

void __stdcall weapon_clear_triggers_and_magazines(long weapon_index)
{
}

bool __fastcall weapon_change_state_and_animation(long weapon_index, long state, bool force)
{
	return true;
}

real __fastcall magnitude3d(vector3f const *vector)
{
	return 1.0f;
}

real __fastcall vector3f_normalize_get_length(vector3f *vector)
{
	return 1.0f;
}

static void check(char const *name, bool passed)
{
	if (!passed)
	{
		printf("FAIL: %s\n", name);
		g_failures++;
	}
}

/* Builds a biped with a weapon in its first slot and no active request. Returns the biped. */
static s_unit_record *build(long setting)
{
	memset(g_objects, 0, sizeof(g_objects));
	memset(g_headers, 0, sizeof(g_headers));
	g_setting = setting;
	g_zoom_cancels = g_exit_updates = 0;
	g_leave_at_zoom_cancel = false;
	g_pool.data = (byte *)g_headers;
	g_instances[0].bytes = (decltype(g_instances[0].bytes))g_weapon_tag;
	g_time.ticks_per_second = 60;
	g_time.seconds_per_tick = 1.0f / 60.0f;
	for (long i = 0; i < k_unit_request_count; i++)
		g_unit_request_definition_table[i] = &g_empty_definition;
	for (long i = 0; i < k_object_count; i++)
		g_headers[i].object = (decltype(g_headers[i].object))g_objects[i];
	s_unit_record *unit = UNIT_RECORD_AT(k_unit);
	unit->actions_offset = k_actions_offset;
	unit->parent_index = NONE;
	unit->parent_seat_index = NONE;
	unit->seat_impulse_ticks = 100; /* long past the push out of the seat */
	memset(unit->current_slots, NONE, sizeof(unit->current_slots));
	memset(unit->desired_slots, NONE, sizeof(unit->desired_slots));
	return unit;
}

static void activate(s_unit_record *unit, long request)
{
	UNIT_ACTIONS_GET(unit)->active[request >> k_unit_request_word_shift] |= 1 << (request & k_unit_request_bit_mask);
}

/* Returns true if a melee request of this unit gets as far as putting the scope away, or false if it is refused. */
static bool melee_goes_ahead()
{
	s_unit_request request;
	memset(&request, 0, sizeof(request));
	g_leave_at_zoom_cancel = true;
	if (__builtin_setjmp(g_melee_goes_ahead))
		return true;
	check("a refused melee says so", !unit_action_melee_attack(k_unit, &request));
	return false;
}

static void test_melee()
{
	for (long setting = 0; setting < 2; setting++)
	{
		build(setting);
		check("a unit on foot strikes", melee_goes_ahead());
		activate(build(setting), _unit_request_vehicle_exit);
		check("only the update refuses a strike while leaving a vehicle", melee_goes_ahead() == !setting);
	}
}

static void test_vehicle_exit()
{
	for (long setting = 0; setting < 2; setting++)
	{
		s_unit_record *unit = build(setting);
		unit->parent_index = 0;
		unit->parent_seat_index = 0;
		check("a unit in a seat goes on leaving it", unit_action_vehicle_exit_update(k_unit, _unit_request_vehicle_exit) &&
			g_exit_updates == 1);

		unit = build(setting);
		unit->parent_index = 0;
		check("only the update stops a unit without a seat",
			unit_action_vehicle_exit_update(k_unit, _unit_request_vehicle_exit) == !setting && g_exit_updates == !setting);

		unit = build(setting);
		unit->parent_seat_index = 0;
		check("only the update stops a unit without a vehicle",
			unit_action_vehicle_exit_update(k_unit, _unit_request_vehicle_exit) == !setting && g_exit_updates == !setting);
	}
}

static void test_draw()
{
	for (long setting = 0; setting < 2; setting++)
	{
		s_unit_record *unit = build(setting);
		unit->desired_slots[_unit_hand_primary] = k_weapon_slot;
		unit->weapon_object_indices[k_weapon_slot] = k_weapon;
		unit->aim_target.target_object_index = k_weapon;
		unit->aim_target.primary_aim_strength = 1.0f;
		unit->aim_target.aim_flags = 1;
		unit_action_draw_weapon(k_unit, 0, true, true, true);
		check("the weapon is drawn", unit->current_slots[_unit_hand_primary] == k_weapon_slot && g_zoom_cancels == 1);
		if (setting)
			check("the update forgets the target", unit->aim_target.target_object_index == NONE &&
				unit->aim_target.primary_aim_strength == 0.0f && unit->aim_target.aim_flags == 0);
		else
			check("the disc keeps the target", unit->aim_target.target_object_index == k_weapon &&
				unit->aim_target.primary_aim_strength == 1.0f && unit->aim_target.aim_flags == 1);
	}
}

/* Returns true if the first step of a lunge over this distance asks for the end of the lunge. */
static bool lunge_ends(real target_distance)
{
	static dword state[0x100];
	static s_biped_physics_move output;
	vector3f still = { 0.0f, 0.0f, 0.0f }, facing = { 1.0f, 0.0f, 0.0f };
	point3f here = { 0.0f, 0.0f, 0.0f }, target = { target_distance, 0.0f, 0.0f };
	memset(state, 0, sizeof(state));
	memset(&output, 0, sizeof(output));
	biped_lunge_step((s_biped_lunge_state *)state, true, &still, &target, &output, target_distance, &facing, &still, &here);
	return (output.flags & k_move_end_mode) != 0;
}

static void test_lunge()
{
	build(1);
	check("a lunge at a target in reach", !lunge_ends(5.0f));
	check("the update ends a lunge at a target out of reach", lunge_ends(5.01f));
	build(0);
	check("the disc does not", !lunge_ends(5.01f));
}

int main()
{
	test_melee();
	test_vehicle_exit();
	test_draw();
	test_lunge();
	printf("title update, actions: %s\n", g_failures ? "FAILED" : "in order");
	return g_failures != 0;
}
