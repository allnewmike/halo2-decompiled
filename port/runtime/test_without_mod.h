/* port/runtime/test_without_mod.h: stand-ins for deltas.c in a test's program that plays no mod. Include it once, after
   the headers of the runtime and at the place of the test's other stand-ins. */
#ifndef PORT_RUNTIME_TEST_WITHOUT_MOD_H
#define PORT_RUNTIME_TEST_WITHOUT_MOD_H

int port_delta_is_set(void) { return 0; }
const struct port_delta_map *port_delta_of(const char *path, const struct port_disc_file *file) { return NULL; }
void port_delta_done(const struct port_delta_map *map) {}
long long port_delta_length(const struct port_delta_map *map) { abort(); }
long port_delta_read(const struct port_delta_map *map, const struct port_disc_file *file, long long place, void *bytes, size_t size) { abort(); }

#endif
