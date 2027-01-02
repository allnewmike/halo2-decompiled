/* port/runtime/deltas_test.cpp: tests a mod over a map of drive d: (deltas.c) through the game's own file calls.

   Start at main. delta_checks.py makes the folder "copy" and the image "disc.iso" with the same maps: own.map, and
   long.map and short.map, which are what the mods long.delta and short.delta make of it. */

#include "test.h"
#include "test_root.h"

/* the host's own calls: on Windows through the runtime's (host_windows.h) */
#ifndef __ELF__
#define snprintf port_host_snprintf
#define rename port_host_rename
#endif
extern "C" int __cdecl snprintf(char *text, size_t size, const char *format, ...);
extern "C" int __cdecl rename(const char *from, const char *to);
extern "C" int __cdecl port_map_copy_is_old(const void *header);

enum { HEADER_BYTES = 0x800, HEADER_PATH = 0x20, PIECE_BYTES = 1000 };

static void set_to(const char *setting, const char *name)
{
	setenv(setting, name ? test_host_path(getenv("HALO2_PORT_ROOT"), name) : "", 1);
}

static HANDLE open_map(const char *name)
{
	char path[64];
	snprintf(path, sizeof(path), "d:\\maps\\%s.map", name);
	return CreateFileA(path, GENERIC_READ, 0, NULL, OPEN_EXISTING, 0, NULL);
}

/* Returns whether two open files have the same length and bytes. Reads pieces that begin at any place. */
static bool same(HANDLE a, HANDLE b)
{
	static char first[PIECE_BYTES], second[PIECE_BYTES];
	DWORD size = GetFileSize(a, NULL), had = 0, now_a, now_b;
	if (size == INVALID_FILE_SIZE || size != GetFileSize(b, NULL) || SetFilePointer(a, 0, NULL, FILE_END) != size)
		return false;
	SetFilePointer(a, 0, NULL, FILE_BEGIN);
	SetFilePointer(b, 0, NULL, FILE_BEGIN);
	do
	{
		if (!ReadFile(a, first, sizeof(first), &now_a, NULL) || !ReadFile(b, second, sizeof(second), &now_b, NULL) ||
			now_a != now_b)
			return false;
		for (DWORD i = 0; i < now_a; i++)
			if (first[i] != second[i])
				return false;
		had += now_a;
	} while (now_a);
	return had == size;
}

/* Returns whether the game now finds in own.map what the map NAME has. */
static bool own_is(const char *name)
{
	HANDLE own = open_map("own"), other = open_map(name);
	bool result = own != INVALID_HANDLE_VALUE && other != INVALID_HANDLE_VALUE && same(own, other);
	CloseHandle(own);
	CloseHandle(other);
	return result;
}

/* puts a mod in the place of another, as the tool does while the game runs */
static void put_in_place(const char *name)
{
	char from[1024];
	test_copy(from, test_host_path(getenv("HALO2_PORT_ROOT"), name));
	rename(from, test_host_path(getenv("HALO2_PORT_ROOT"), "now.delta"));
}

static void each_mod()
{
	set_to("HALO2_PORT_DELTA", "long.delta");
	TEST_CHECK("ReadFile", "a mod that makes the map longer", own_is("long"));
	set_to("HALO2_PORT_DELTA", "short.delta");
	TEST_CHECK("ReadFile", "a mod that keeps the map's length", own_is("short"));
	set_to("HALO2_PORT_DELTA", "other.delta");
	HANDLE own = open_map("own");
	set_to("HALO2_PORT_DELTA", NULL);
	HANDLE plain = open_map("own");
	TEST_CHECK("ReadFile", "a mod for another version of the map changes nothing", same(own, plain));
	CloseHandle(own);
	set_to("HALO2_PORT_DELTA", "cut.delta");
	own = open_map("own");
	TEST_CHECK("ReadFile", "a damaged mod changes nothing", same(own, plain));
	CloseHandle(own);
	set_to("HALO2_PORT_DELTA", "none.delta");
	own = open_map("own");
	TEST_CHECK("ReadFile", "a mod that is not there changes nothing", same(own, plain));
	CloseHandle(own);
	CloseHandle(plain);
	set_to("HALO2_PORT_DELTA", "long.delta");
	own = CreateFileA("d:\\maps\\own.map", GENERIC_WRITE, 0, NULL, OPEN_EXISTING, 0, NULL);
	if (own != INVALID_HANDLE_VALUE)
		CloseHandle(own); /* (in a folder the game could write to its map, which it never does) */
	TEST_CHECK("ReadFile", "the mod is still there after that", own_is("long"));
}

static void written_again()
{
	static char header[HEADER_BYTES];
	DWORD had;
	put_in_place("long.delta");
	set_to("HALO2_PORT_DELTA", "now.delta");
	HANDLE before = open_map("own"), expected = open_map("long");
	ReadFile(before, header, sizeof(header), &had, NULL);
	test_copy(header + HEADER_PATH, "d:\\maps\\own.map");
	TEST_CHECK("port_map_copy_is_old", "a copy of the map as it is", !port_map_copy_is_old(header));
	put_in_place("short.delta");
	TEST_CHECK("port_map_copy_is_old", "a copy from before the mod was written again", port_map_copy_is_old(header));
	TEST_CHECK("ReadFile", "the map has the mod that was written again", own_is("short"));
	TEST_CHECK("ReadFile", "a map that was open keeps the one it began with", same(before, expected));
	CloseHandle(before);
	CloseHandle(expected);
	set_to("HALO2_PORT_DELTA", NULL);
	TEST_CHECK("port_map_copy_is_old", "never without a mod", !port_map_copy_is_old(header));
}

int main()
{
	test_own_root();
	set_to("HALO2_PORT_DRIVE_D", "copy");
	each_mod();
	set_to("HALO2_PORT_DRIVE_D", "disc.iso");
	each_mod();
	written_again();
	printf("done %d failures\n", test_failures);
	return test_failures != 0;
}
