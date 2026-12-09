/* libstreamdb_wrapper.c */
#include "streamdb.h"
#include <stdlib.h>     // malloc/free — implicit decl is an error under gcc 14+
#include <string.h>
#include <uuid/uuid.h>  // For GUID generation

/* Wrapper for streamdb_open_with_config: config is a JSON object string (or NULL).
 * Recognised key: "flush_interval_ms" (positive integer). Anything else, or a
 * malformed value, falls back to the 5000 ms default. */
StreamDB* streamdb_open_with_config(const char* path, const char* config) {
    int flush_ms = 5000;
    if (config) {
        const char* p = strstr(config, "\"flush_interval_ms\"");
        if (p) {
            p = strchr(p + sizeof("\"flush_interval_ms\"") - 1, ':');
            if (p) {
                long v = strtol(p + 1, NULL, 10);
                if (v > 0 && v <= 86400000) flush_ms = (int)v;
            }
        }
    }
    return streamdb_init(path, flush_ms);
}

/* Wrapper for streamdb_write_document that returns GUID */
char* streamdb_write_document(StreamDB* db, const char* path, 
                               const void* data, size_t size) {
    // Insert the data
    int result = streamdb_insert(db, (const unsigned char*)path, strlen(path), 
                                 data, size);
    
    if (!result) return NULL;
    
    // Generate a GUID to return
    uuid_t uuid;
    uuid_generate(uuid);
    
    char* guid_str = malloc(37);  // UUID string is 36 chars + null
    if (!guid_str) return NULL;
    
    uuid_unparse(uuid, guid_str);
    return guid_str;
}

/* Wrapper for streamdb_search */
char** streamdb_search(StreamDB* db, const char* prefix, size_t* count) {
    Result* results = streamdb_prefix_search(db, 
                                             (const unsigned char*)prefix, 
                                             strlen(prefix));
    
    // Count results
    *count = 0;
    for (Result* r = results; r; r = r->next) (*count)++;
    
    if (*count == 0) {
        streamdb_free_results(results);
        return NULL;
    }
    
    // Allocate array of strings
    char** paths = malloc(sizeof(char*) * (*count));
    if (!paths) {
        streamdb_free_results(results);
        return NULL;
    }
    
    // Copy keys to array
    size_t i = 0;
    for (Result* r = results; r; r = r->next) {
        paths[i] = malloc(r->key_len + 1);
        if (paths[i]) {
            memcpy(paths[i], r->key, r->key_len);
            paths[i][r->key_len] = '\0';
            i++;
        }
    }
    
    streamdb_free_results(results);
    return paths;
}

/* Quick mode: base StreamDB's only durability/latency knob is the flush
 * interval, so "quick" shortens it (200 ms) and "durable" restores the default
 * (5000 ms). Takes effect on the next background sweep; an explicit
 * streamdb_flush() is unaffected. */
void streamdb_set_quick_mode(StreamDB* db, int quick) {
    streamdb_set_flush_interval(db, quick ? 200 : 5000);
}

/* Async stubs - not supported in base StreamDB */
int streamdb_get_async(StreamDB* db, const char* path,
                       void* callback, void* user_data) {
    (void)db; (void)path; (void)callback; (void)user_data;
    return -1;  /* ENOSYS: use the synchronous streamdb_get */
}

int streamdb_begin_async_transaction(StreamDB* db, void* callback, 
                                      void* user_data) {
    return -1;  // Not supported
}

int streamdb_commit_async_transaction(StreamDB* db, void* callback, 
                                       void* user_data) {
    return -1;  // Not supported
}

int streamdb_rollback_async_transaction(StreamDB* db, void* callback, 
                                         void* user_data) {
    return -1;  // Not supported
}
