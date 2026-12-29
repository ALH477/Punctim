/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * Godot 4.x GDExtension (C API) wrapping libpunctim.
 * Targets the official gdextension_interface.h and 64-bit float_64 sizes:
 * String/StringName = 8, Variant = 24, PackedByteArray = 16, Dictionary = 8.
 */
#include "gdextension_interface.h"
#include "punctim.h"
#include "punctim_opus.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if defined(_WIN32)
#define GDE_EXPORT __declspec(dllexport)
#elif defined(__GNUC__)
#define GDE_EXPORT __attribute__((visibility("default")))
#else
#define GDE_EXPORT
#endif

#define STRING_SIZE 8
#define STRING_NAME_SIZE 8
#define VARIANT_SIZE 24
#define DICTIONARY_SIZE 8
#define PACKED_BYTE_ARRAY_SIZE 16
#define PACKED_BYTE_ARRAY_SIZE_HASH 3173160232LL
#define OBJECT_EMIT_SIGNAL_HASH 4047867050LL

typedef struct { uint8_t data[STRING_SIZE]; } GdString;
typedef struct { uint8_t data[STRING_NAME_SIZE]; } GdStringName;
typedef struct { uint8_t data[VARIANT_SIZE]; } GdVariant;
typedef struct { uint8_t data[DICTIONARY_SIZE]; } GdDictionary;
typedef struct { uint8_t data[PACKED_BYTE_ARRAY_SIZE]; } GdPackedByteArray;

typedef struct {
    GDExtensionObjectPtr object;
    punctim_ctx_t *ctx;
    punctim_opus_t *opus;
    int policy;
    GdStringName verdict_emitted;
    GdStringName audio_flagged;
} PunctimModerator;

static GDExtensionClassLibraryPtr class_library;

static GDExtensionInterfaceMemAlloc mem_alloc;
static GDExtensionInterfaceMemFree mem_free;
static GDExtensionInterfaceStringNameNewWithLatin1Chars string_name_new_latin1;
static GDExtensionInterfaceStringNewWithUtf8Chars string_new_utf8;
static GDExtensionInterfaceStringToUtf8Chars string_to_utf8;
static GDExtensionInterfaceVariantGetPtrDestructor variant_get_ptr_destructor;
static GDExtensionInterfaceVariantGetPtrConstructor variant_get_ptr_constructor;
static GDExtensionInterfaceVariantGetPtrBuiltinMethod variant_get_ptr_builtin_method;
static GDExtensionInterfaceGetVariantFromTypeConstructor get_variant_from_type;
static GDExtensionInterfaceGetVariantToTypeConstructor get_variant_to_type;
static GDExtensionInterfaceVariantGetType variant_get_type;
static GDExtensionInterfaceVariantDestroy variant_destroy;
static GDExtensionInterfaceClassdbRegisterExtensionClass2 register_class2;
static GDExtensionInterfaceClassdbRegisterExtensionClassMethod register_method;
static GDExtensionInterfaceClassdbRegisterExtensionClassSignal register_signal;
static GDExtensionInterfaceClassdbUnregisterExtensionClass unregister_class;
static GDExtensionInterfaceClassdbConstructObject construct_object;
static GDExtensionInterfaceClassdbConstructObject2 construct_object2;
static GDExtensionInterfaceObjectSetInstance object_set_instance;
static GDExtensionInterfaceObjectDestroy object_destroy;
static GDExtensionInterfaceClassdbGetMethodBind get_method_bind;
static GDExtensionInterfaceObjectMethodBindCall method_bind_call;
static GDExtensionInterfacePackedByteArrayOperatorIndexConst packed_byte_index;
static GDExtensionInterfaceDictionaryOperatorIndex dictionary_index;

static GDExtensionPtrDestructor string_name_destructor;
static GDExtensionPtrDestructor string_destructor;
static GDExtensionPtrDestructor dictionary_destructor;
static GDExtensionPtrDestructor packed_byte_destructor;
static GDExtensionPtrConstructor dictionary_constructor;
static GDExtensionPtrBuiltInMethod packed_byte_size;
static GDExtensionVariantFromTypeConstructorFunc variant_from_int;
static GDExtensionVariantFromTypeConstructorFunc variant_from_float;
static GDExtensionVariantFromTypeConstructorFunc variant_from_string;
static GDExtensionVariantFromTypeConstructorFunc variant_from_string_name;
static GDExtensionVariantFromTypeConstructorFunc variant_from_dictionary;
static GDExtensionTypeFromVariantConstructorFunc int_from_variant;
static GDExtensionTypeFromVariantConstructorFunc string_from_variant;
static GDExtensionTypeFromVariantConstructorFunc packed_byte_from_variant;
static GDExtensionMethodBindPtr object_emit_signal;

static void sn_new(GdStringName *out, const char *s)
{
    string_name_new_latin1(out, s, 0);
}

static void sn_free(GdStringName *s)
{
    if (string_name_destructor)
        string_name_destructor(s);
}

static char *variant_to_utf8(GDExtensionConstVariantPtr v)
{
    GdString str;
    GDExtensionInt n;
    char *buf;
    if (variant_get_type(v) != GDEXTENSION_VARIANT_TYPE_STRING)
        return NULL;
    string_from_variant(&str, (GDExtensionVariantPtr)v);
    n = string_to_utf8(&str, NULL, 0);
    buf = (char *)malloc((size_t)n + 1);
    if (!buf) {
        string_destructor(&str);
        return NULL;
    }
    if (n > 0)
        string_to_utf8(&str, buf, n);
    buf[n] = '\0';
    string_destructor(&str);
    return buf;
}

static int packed_bytes(GDExtensionConstVariantPtr v, const uint8_t **out, int64_t *len)
{
    GdPackedByteArray arr;
    if (variant_get_type(v) != GDEXTENSION_VARIANT_TYPE_PACKED_BYTE_ARRAY)
        return -1;
    packed_byte_from_variant(&arr, (GDExtensionVariantPtr)v);
    packed_byte_size(&arr, NULL, len, 0);
    *out = (*len > 0) ? packed_byte_index(&arr, 0) : NULL;
    /* Copy into a malloc buffer so the PackedByteArray can be destroyed. */
    if (*len > 0 && *out) {
        uint8_t *copy = (uint8_t *)malloc((size_t)*len);
        if (!copy) {
            packed_byte_destructor(&arr);
            return -1;
        }
        memcpy(copy, *out, (size_t)*len);
        *out = copy;
    } else {
        *out = NULL;
        *len = 0;
    }
    packed_byte_destructor(&arr);
    return 0;
}

static void dict_set_int(GdDictionary *dict, const char *key, int64_t value)
{
    GdString kstr;
    GdVariant kvar, vvar;
    GDExtensionVariantPtr slot;
    string_new_utf8(&kstr, key);
    variant_from_string(&kvar, &kstr);
    variant_from_int(&vvar, &value);
    slot = dictionary_index(dict, &kvar);
    if (slot) {
        variant_destroy(slot);
        /* dictionary_index returns a live slot; assign by copy via reconstruct */
        memcpy(slot, &vvar, sizeof(vvar));
        memset(&vvar, 0, sizeof(vvar)); /* ownership moved */
    } else {
        variant_destroy(&vvar);
    }
    variant_destroy(&kvar);
    string_destructor(&kstr);
}

static void dict_set_float(GdDictionary *dict, const char *key, double value)
{
    GdString kstr;
    GdVariant kvar, vvar;
    GDExtensionVariantPtr slot;
    string_new_utf8(&kstr, key);
    variant_from_string(&kvar, &kstr);
    variant_from_float(&vvar, &value);
    slot = dictionary_index(dict, &kvar);
    if (slot) {
        variant_destroy(slot);
        memcpy(slot, &vvar, sizeof(vvar));
        memset(&vvar, 0, sizeof(vvar));
    } else {
        variant_destroy(&vvar);
    }
    variant_destroy(&kvar);
    string_destructor(&kstr);
}

static void dict_set_str(GdDictionary *dict, const char *key, const char *value)
{
    GdString kstr, vstr;
    GdVariant kvar, vvar;
    GDExtensionVariantPtr slot;
    string_new_utf8(&kstr, key);
    string_new_utf8(&vstr, value ? value : "");
    variant_from_string(&kvar, &kstr);
    variant_from_string(&vvar, &vstr);
    slot = dictionary_index(dict, &kvar);
    if (slot) {
        variant_destroy(slot);
        memcpy(slot, &vvar, sizeof(vvar));
        memset(&vvar, 0, sizeof(vvar));
    } else {
        variant_destroy(&vvar);
    }
    variant_destroy(&kvar);
    string_destructor(&kstr);
    string_destructor(&vstr);
}

static void verdict_to_dict(const punctim_verdict_t *v, GdDictionary *dict)
{
    dict_set_int(dict, "severity", v->severity);
    dict_set_int(dict, "category", v->category);
    dict_set_int(dict, "recommended_action", v->recommended_action);
    dict_set_int(dict, "auto_escalate", v->auto_escalate);
    dict_set_int(dict, "child_safety", v->child_safety);
    dict_set_str(dict, "peer_id", v->peer_id);
    dict_set_str(dict, "rationale", v->rationale);
}

static void audio_to_dict(const punctim_audio_event_t *e, GdDictionary *dict)
{
    dict_set_int(dict, "kind", e->kind);
    dict_set_int(dict, "vad", e->vad);
    dict_set_float(dict, "rms", (double)e->rms);
    dict_set_float(dict, "clip_ratio", (double)e->clip_ratio);
    dict_set_str(dict, "peer_id", e->peer_id);
}

static void emit_dict_signal(PunctimModerator *self, GdStringName *signal, GdDictionary *dict)
{
    GdVariant arg_name, arg_dict, ret;
    GDExtensionConstVariantPtr args[2];
    GDExtensionCallError err;
    if (!object_emit_signal || !self->object)
        return;
    variant_from_string_name(&arg_name, signal);
    variant_from_dictionary(&arg_dict, dict);
    args[0] = &arg_name;
    args[1] = &arg_dict;
    memset(&err, 0, sizeof(err));
    method_bind_call(object_emit_signal, self->object, args, 2, &ret, &err);
    variant_destroy(&arg_name);
    variant_destroy(&arg_dict);
    variant_destroy(&ret);
}

static void reopen_ctx(PunctimModerator *self, int policy)
{
    if (self->ctx)
        punctim_ctx_destroy(self->ctx);
    self->policy = policy;
    self->ctx = punctim_ctx_create((punctim_policy_t)policy);
}

static void moderator_set_policy(PunctimModerator *self, int64_t policy)
{
    if (policy < 0 || policy > 2)
        policy = PUNCTIM_POLICY_GAME_SERVER;
    reopen_ctx(self, (int)policy);
}

static void moderator_ingest_text(PunctimModerator *self, const char *peer, const char *text,
                                  GdDictionary *out)
{
    punctim_verdict_t v;
    memset(&v, 0, sizeof(v));
    if (self->ctx)
        punctim_ingest_text(self->ctx, peer, text, &v);
    verdict_to_dict(&v, out);
    if (v.category != PUNCTIM_CAT_NONE)
        emit_dict_signal(self, &self->verdict_emitted, out);
}

static void moderator_ingest_pcm16(PunctimModerator *self, const char *peer, const uint8_t *bytes,
                                   int64_t nbytes, GdDictionary *out)
{
    punctim_audio_event_t ev;
    punctim_verdict_t v;
    size_t nsamples = (size_t)nbytes / 2;
    int16_t *samples = NULL;
    memset(&ev, 0, sizeof(ev));
    memset(&v, 0, sizeof(v));
    if (nsamples > 0) {
        samples = (int16_t *)malloc(nsamples * sizeof(int16_t));
        if (samples)
            memcpy(samples, bytes, nsamples * 2);
    }
    if (self->ctx)
        punctim_ingest_pcm16(self->ctx, peer, samples, nsamples, &ev, &v);
    free(samples);
    audio_to_dict(&ev, out);
    dict_set_int(out, "severity", v.severity);
    dict_set_int(out, "category", v.category);
    dict_set_int(out, "recommended_action", v.recommended_action);
    dict_set_str(out, "rationale", v.rationale);
    emit_dict_signal(self, &self->audio_flagged, out);
    if (v.category != PUNCTIM_CAT_NONE) {
        GdDictionary vd;
        dictionary_constructor(&vd, NULL);
        verdict_to_dict(&v, &vd);
        emit_dict_signal(self, &self->verdict_emitted, &vd);
        dictionary_destructor(&vd);
    }
}

static void moderator_ingest_frame(PunctimModerator *self, const uint8_t *bytes, int64_t nbytes,
                                   GdDictionary *out)
{
    punctim_verdict_t v;
    memset(&v, 0, sizeof(v));
    if (self->ctx)
        punctim_ingest_unit(self->ctx, bytes, (size_t)nbytes, &v);
    verdict_to_dict(&v, out);
    if (v.category != PUNCTIM_CAT_NONE)
        emit_dict_signal(self, &self->verdict_emitted, out);
}

static GDExtensionPropertyInfo make_prop(GDExtensionVariantType type, const char *name)
{
    GDExtensionPropertyInfo info;
    GdStringName *n = (GdStringName *)mem_alloc(sizeof(GdStringName));
    GdString *hint = (GdString *)mem_alloc(sizeof(GdString));
    GdStringName *cls = (GdStringName *)mem_alloc(sizeof(GdStringName));
    sn_new(n, name ? name : "");
    string_new_utf8(hint, "");
    sn_new(cls, "");
    memset(&info, 0, sizeof(info));
    info.type = type;
    info.name = n;
    info.class_name = cls;
    info.hint = 0;
    info.hint_string = hint;
    info.usage = 6;
    return info;
}

static void free_prop(GDExtensionPropertyInfo *info)
{
    if (info->name) {
        sn_free((GdStringName *)info->name);
        mem_free(info->name);
    }
    if (info->class_name) {
        sn_free((GdStringName *)info->class_name);
        mem_free(info->class_name);
    }
    if (info->hint_string) {
        string_destructor(info->hint_string);
        mem_free(info->hint_string);
    }
}

static void bind_signal_dict(const char *signal_name, const char *arg_name)
{
    GdStringName cls, sig;
    GDExtensionPropertyInfo arg = make_prop(GDEXTENSION_VARIANT_TYPE_DICTIONARY, arg_name);
    sn_new(&cls, "PunctimModerator");
    sn_new(&sig, signal_name);
    register_signal(class_library, &cls, &sig, &arg, 1);
    sn_free(&cls);
    sn_free(&sig);
    free_prop(&arg);
}

static void call_set_policy(void *userdata, GDExtensionClassInstancePtr instance,
                            const GDExtensionConstVariantPtr *args, GDExtensionInt argc,
                            GDExtensionVariantPtr ret, GDExtensionCallError *err)
{
    int64_t policy = 1;
    (void)userdata;
    (void)ret;
    if (argc < 1) {
        err->error = GDEXTENSION_CALL_ERROR_TOO_FEW_ARGUMENTS;
        err->expected = 1;
        return;
    }
    if (variant_get_type(args[0]) != GDEXTENSION_VARIANT_TYPE_INT) {
        err->error = GDEXTENSION_CALL_ERROR_INVALID_ARGUMENT;
        err->argument = 0;
        err->expected = GDEXTENSION_VARIANT_TYPE_INT;
        return;
    }
    int_from_variant(&policy, (GDExtensionVariantPtr)args[0]);
    moderator_set_policy((PunctimModerator *)instance, policy);
}

static void ptr_set_policy(void *userdata, GDExtensionClassInstancePtr instance,
                           const GDExtensionConstTypePtr *args, GDExtensionTypePtr ret)
{
    (void)userdata;
    (void)ret;
    moderator_set_policy((PunctimModerator *)instance, *(const int64_t *)args[0]);
}

static void call_ingest_text(void *userdata, GDExtensionClassInstancePtr instance,
                             const GDExtensionConstVariantPtr *args, GDExtensionInt argc,
                             GDExtensionVariantPtr ret, GDExtensionCallError *err)
{
    char *peer, *text;
    GdDictionary dict;
    (void)userdata;
    if (argc < 2) {
        err->error = GDEXTENSION_CALL_ERROR_TOO_FEW_ARGUMENTS;
        err->expected = 2;
        return;
    }
    peer = variant_to_utf8(args[0]);
    text = variant_to_utf8(args[1]);
    if (!peer || !text) {
        free(peer);
        free(text);
        err->error = GDEXTENSION_CALL_ERROR_INVALID_ARGUMENT;
        err->expected = GDEXTENSION_VARIANT_TYPE_STRING;
        return;
    }
    dictionary_constructor(&dict, NULL);
    moderator_ingest_text((PunctimModerator *)instance, peer, text, &dict);
    variant_from_dictionary(ret, &dict);
    dictionary_destructor(&dict);
    free(peer);
    free(text);
}

static void ptr_ingest_text(void *userdata, GDExtensionClassInstancePtr instance,
                            const GDExtensionConstTypePtr *args, GDExtensionTypePtr ret)
{
    GdString *peer_s = (GdString *)args[0];
    GdString *text_s = (GdString *)args[1];
    GDExtensionInt pn, tn;
    char *peer, *text;
    GdDictionary dict;
    (void)userdata;
    pn = string_to_utf8(peer_s, NULL, 0);
    tn = string_to_utf8(text_s, NULL, 0);
    peer = (char *)malloc((size_t)pn + 1);
    text = (char *)malloc((size_t)tn + 1);
    if (!peer || !text) {
        free(peer);
        free(text);
        return;
    }
    if (pn)
        string_to_utf8(peer_s, peer, pn);
    if (tn)
        string_to_utf8(text_s, text, tn);
    peer[pn] = '\0';
    text[tn] = '\0';
    dictionary_constructor(&dict, NULL);
    moderator_ingest_text((PunctimModerator *)instance, peer, text, &dict);
    memcpy(ret, &dict, sizeof(dict));
    free(peer);
    free(text);
}

static void call_ingest_pcm(void *userdata, GDExtensionClassInstancePtr instance,
                            const GDExtensionConstVariantPtr *args, GDExtensionInt argc,
                            GDExtensionVariantPtr ret, GDExtensionCallError *err)
{
    char *peer;
    const uint8_t *bytes = NULL;
    int64_t n = 0;
    GdDictionary dict;
    (void)userdata;
    if (argc < 2) {
        err->error = GDEXTENSION_CALL_ERROR_TOO_FEW_ARGUMENTS;
        err->expected = 2;
        return;
    }
    peer = variant_to_utf8(args[0]);
    if (!peer || packed_bytes(args[1], &bytes, &n) != 0) {
        free(peer);
        free((void *)bytes);
        err->error = GDEXTENSION_CALL_ERROR_INVALID_ARGUMENT;
        return;
    }
    dictionary_constructor(&dict, NULL);
    moderator_ingest_pcm16((PunctimModerator *)instance, peer, bytes, n, &dict);
    variant_from_dictionary(ret, &dict);
    dictionary_destructor(&dict);
    free(peer);
    free((void *)bytes);
}

static void ptr_ingest_pcm(void *userdata, GDExtensionClassInstancePtr instance,
                           const GDExtensionConstTypePtr *args, GDExtensionTypePtr ret)
{
    GdString *peer_s = (GdString *)args[0];
    const GdPackedByteArray *arr = (const GdPackedByteArray *)args[1];
    GDExtensionInt pn;
    int64_t n = 0;
    char *peer;
    const uint8_t *bytes;
    uint8_t *copy = NULL;
    GdDictionary dict;
    (void)userdata;
    pn = string_to_utf8(peer_s, NULL, 0);
    peer = (char *)malloc((size_t)pn + 1);
    if (!peer)
        return;
    if (pn)
        string_to_utf8(peer_s, peer, pn);
    peer[pn] = '\0';
    packed_byte_size((GDExtensionTypePtr)arr, NULL, &n, 0);
    bytes = n > 0 ? packed_byte_index(arr, 0) : NULL;
    if (n > 0 && bytes) {
        copy = (uint8_t *)malloc((size_t)n);
        if (copy)
            memcpy(copy, bytes, (size_t)n);
    }
    dictionary_constructor(&dict, NULL);
    moderator_ingest_pcm16((PunctimModerator *)instance, peer, copy, n, &dict);
    memcpy(ret, &dict, sizeof(dict));
    free(peer);
    free(copy);
}

static void call_ingest_frame(void *userdata, GDExtensionClassInstancePtr instance,
                              const GDExtensionConstVariantPtr *args, GDExtensionInt argc,
                              GDExtensionVariantPtr ret, GDExtensionCallError *err)
{
    const uint8_t *bytes = NULL;
    int64_t n = 0;
    GdDictionary dict;
    (void)userdata;
    if (argc < 1) {
        err->error = GDEXTENSION_CALL_ERROR_TOO_FEW_ARGUMENTS;
        err->expected = 1;
        return;
    }
    if (packed_bytes(args[0], &bytes, &n) != 0) {
        err->error = GDEXTENSION_CALL_ERROR_INVALID_ARGUMENT;
        err->expected = GDEXTENSION_VARIANT_TYPE_PACKED_BYTE_ARRAY;
        return;
    }
    dictionary_constructor(&dict, NULL);
    moderator_ingest_frame((PunctimModerator *)instance, bytes, n, &dict);
    variant_from_dictionary(ret, &dict);
    dictionary_destructor(&dict);
    free((void *)bytes);
}

static void ptr_ingest_frame(void *userdata, GDExtensionClassInstancePtr instance,
                             const GDExtensionConstTypePtr *args, GDExtensionTypePtr ret)
{
    const GdPackedByteArray *arr = (const GdPackedByteArray *)args[0];
    int64_t n = 0;
    const uint8_t *bytes;
    uint8_t *copy = NULL;
    GdDictionary dict;
    (void)userdata;
    packed_byte_size((GDExtensionTypePtr)arr, NULL, &n, 0);
    bytes = n > 0 ? packed_byte_index(arr, 0) : NULL;
    if (n > 0 && bytes) {
        copy = (uint8_t *)malloc((size_t)n);
        if (copy)
            memcpy(copy, bytes, (size_t)n);
    }
    dictionary_constructor(&dict, NULL);
    moderator_ingest_frame((PunctimModerator *)instance, copy, n, &dict);
    memcpy(ret, &dict, sizeof(dict));
    free(copy);
}

static void register_one_method(const char *method, void *userdata,
                                GDExtensionClassMethodCall call_fn,
                                GDExtensionClassMethodPtrCall ptr_fn, int has_ret,
                                GDExtensionVariantType ret_type, int argc,
                                const char **arg_names, const GDExtensionVariantType *arg_types)
{
    GdStringName cls, meth;
    GDExtensionPropertyInfo retinfo;
    GDExtensionPropertyInfo args_info[2];
    GDExtensionClassMethodArgumentMetadata meta[2];
    GDExtensionClassMethodInfo info;
    int i;

    sn_new(&cls, "PunctimModerator");
    sn_new(&meth, method);
    memset(&info, 0, sizeof(info));
    info.name = &meth;
    info.method_userdata = userdata;
    info.call_func = call_fn;
    info.ptrcall_func = ptr_fn;
    info.method_flags = GDEXTENSION_METHOD_FLAGS_DEFAULT;
    info.has_return_value = has_ret;
    if (has_ret) {
        retinfo = make_prop(ret_type, "");
        info.return_value_info = &retinfo;
        info.return_value_metadata = GDEXTENSION_METHOD_ARGUMENT_METADATA_NONE;
    }
    info.argument_count = (uint32_t)argc;
    for (i = 0; i < argc; i++) {
        args_info[i] = make_prop(arg_types[i], arg_names[i]);
        meta[i] = (arg_types[i] == GDEXTENSION_VARIANT_TYPE_INT)
                      ? GDEXTENSION_METHOD_ARGUMENT_METADATA_INT_IS_INT64
                      : GDEXTENSION_METHOD_ARGUMENT_METADATA_NONE;
    }
    info.arguments_info = argc ? args_info : NULL;
    info.arguments_metadata = argc ? meta : NULL;
    register_method(class_library, &cls, &info);
    sn_free(&cls);
    sn_free(&meth);
    if (has_ret)
        free_prop(&retinfo);
    for (i = 0; i < argc; i++)
        free_prop(&args_info[i]);
}

static GDExtensionObjectPtr moderator_create(void *userdata)
{
    GdStringName parent, cls;
    GDExtensionObjectPtr obj;
    PunctimModerator *self;
    (void)userdata;
    sn_new(&parent, "RefCounted");
    if (construct_object2)
        obj = construct_object2(&parent);
    else
        obj = construct_object(&parent);
    sn_free(&parent);
    self = (PunctimModerator *)mem_alloc(sizeof(PunctimModerator));
    memset(self, 0, sizeof(*self));
    self->object = obj;
    self->policy = PUNCTIM_POLICY_GAME_SERVER;
    self->ctx = punctim_ctx_create(PUNCTIM_POLICY_GAME_SERVER);
    if (punctim_opus_available())
        self->opus = punctim_opus_create(48000, 1);
    sn_new(&self->verdict_emitted, "verdict_emitted");
    sn_new(&self->audio_flagged, "audio_flagged");
    sn_new(&cls, "PunctimModerator");
    object_set_instance(obj, &cls, self);
    sn_free(&cls);
    return obj;
}

static void moderator_free(void *userdata, GDExtensionClassInstancePtr instance)
{
    PunctimModerator *self = (PunctimModerator *)instance;
    (void)userdata;
    if (!self)
        return;
    if (self->opus)
        punctim_opus_destroy(self->opus);
    if (self->ctx)
        punctim_ctx_destroy(self->ctx);
    sn_free(&self->verdict_emitted);
    sn_free(&self->audio_flagged);
    mem_free(self);
}

static void initialize_module(void *userdata, GDExtensionInitializationLevel level)
{
    GdStringName cls, parent, native, method;
    GDExtensionClassCreationInfo2 info;
    const char *text_names[2] = {"peer_id", "text"};
    GDExtensionVariantType text_types[2] = {GDEXTENSION_VARIANT_TYPE_STRING,
                                            GDEXTENSION_VARIANT_TYPE_STRING};
    const char *pcm_names[2] = {"peer_id", "pcm16"};
    GDExtensionVariantType pcm_types[2] = {GDEXTENSION_VARIANT_TYPE_STRING,
                                           GDEXTENSION_VARIANT_TYPE_PACKED_BYTE_ARRAY};
    const char *frame_names[1] = {"unit"};
    GDExtensionVariantType frame_types[1] = {GDEXTENSION_VARIANT_TYPE_PACKED_BYTE_ARRAY};
    const char *policy_names[1] = {"policy"};
    GDExtensionVariantType policy_types[1] = {GDEXTENSION_VARIANT_TYPE_INT};
    (void)userdata;
    if (level != GDEXTENSION_INITIALIZATION_SCENE)
        return;

    sn_new(&native, "Object");
    sn_new(&method, "emit_signal");
    object_emit_signal = get_method_bind(&native, &method, OBJECT_EMIT_SIGNAL_HASH);
    sn_free(&native);
    sn_free(&method);

    sn_new(&cls, "PunctimModerator");
    sn_new(&parent, "RefCounted");
    memset(&info, 0, sizeof(info));
    info.is_exposed = 1;
    info.create_instance_func = moderator_create;
    info.free_instance_func = moderator_free;
    register_class2(class_library, &cls, &parent, &info);
    sn_free(&cls);
    sn_free(&parent);

    register_one_method("set_policy", NULL, call_set_policy, ptr_set_policy, 0,
                        GDEXTENSION_VARIANT_TYPE_NIL, 1, policy_names, policy_types);
    register_one_method("ingest_text", NULL, call_ingest_text, ptr_ingest_text, 1,
                        GDEXTENSION_VARIANT_TYPE_DICTIONARY, 2, text_names, text_types);
    register_one_method("ingest_pcm16", NULL, call_ingest_pcm, ptr_ingest_pcm, 1,
                        GDEXTENSION_VARIANT_TYPE_DICTIONARY, 2, pcm_names, pcm_types);
    register_one_method("ingest_frame", NULL, call_ingest_frame, ptr_ingest_frame, 1,
                        GDEXTENSION_VARIANT_TYPE_DICTIONARY, 1, frame_names, frame_types);
    bind_signal_dict("verdict_emitted", "verdict");
    bind_signal_dict("audio_flagged", "event");
}

static void deinitialize_module(void *userdata, GDExtensionInitializationLevel level)
{
    GdStringName cls;
    (void)userdata;
    if (level != GDEXTENSION_INITIALIZATION_SCENE)
        return;
    sn_new(&cls, "PunctimModerator");
    unregister_class(class_library, &cls);
    sn_free(&cls);
}

static void load_api(GDExtensionInterfaceGetProcAddress get_proc)
{
    GdStringName size_name;
    mem_alloc = (GDExtensionInterfaceMemAlloc)get_proc("mem_alloc");
    mem_free = (GDExtensionInterfaceMemFree)get_proc("mem_free");
    string_name_new_latin1 =
        (GDExtensionInterfaceStringNameNewWithLatin1Chars)get_proc("string_name_new_with_latin1_chars");
    string_new_utf8 = (GDExtensionInterfaceStringNewWithUtf8Chars)get_proc("string_new_with_utf8_chars");
    string_to_utf8 = (GDExtensionInterfaceStringToUtf8Chars)get_proc("string_to_utf8_chars");
    variant_get_ptr_destructor =
        (GDExtensionInterfaceVariantGetPtrDestructor)get_proc("variant_get_ptr_destructor");
    variant_get_ptr_constructor =
        (GDExtensionInterfaceVariantGetPtrConstructor)get_proc("variant_get_ptr_constructor");
    variant_get_ptr_builtin_method =
        (GDExtensionInterfaceVariantGetPtrBuiltinMethod)get_proc("variant_get_ptr_builtin_method");
    get_variant_from_type =
        (GDExtensionInterfaceGetVariantFromTypeConstructor)get_proc("get_variant_from_type_constructor");
    get_variant_to_type =
        (GDExtensionInterfaceGetVariantToTypeConstructor)get_proc("get_variant_to_type_constructor");
    variant_get_type = (GDExtensionInterfaceVariantGetType)get_proc("variant_get_type");
    variant_destroy = (GDExtensionInterfaceVariantDestroy)get_proc("variant_destroy");
    register_class2 =
        (GDExtensionInterfaceClassdbRegisterExtensionClass2)get_proc("classdb_register_extension_class2");
    register_method = (GDExtensionInterfaceClassdbRegisterExtensionClassMethod)get_proc(
        "classdb_register_extension_class_method");
    register_signal = (GDExtensionInterfaceClassdbRegisterExtensionClassSignal)get_proc(
        "classdb_register_extension_class_signal");
    unregister_class =
        (GDExtensionInterfaceClassdbUnregisterExtensionClass)get_proc("classdb_unregister_extension_class");
    construct_object = (GDExtensionInterfaceClassdbConstructObject)get_proc("classdb_construct_object");
    construct_object2 = (GDExtensionInterfaceClassdbConstructObject2)get_proc("classdb_construct_object2");
    object_set_instance = (GDExtensionInterfaceObjectSetInstance)get_proc("object_set_instance");
    object_destroy = (GDExtensionInterfaceObjectDestroy)get_proc("object_destroy");
    get_method_bind = (GDExtensionInterfaceClassdbGetMethodBind)get_proc("classdb_get_method_bind");
    method_bind_call = (GDExtensionInterfaceObjectMethodBindCall)get_proc("object_method_bind_call");
    packed_byte_index =
        (GDExtensionInterfacePackedByteArrayOperatorIndexConst)get_proc("packed_byte_array_operator_index_const");
    dictionary_index = (GDExtensionInterfaceDictionaryOperatorIndex)get_proc("dictionary_operator_index");

    string_name_destructor = variant_get_ptr_destructor(GDEXTENSION_VARIANT_TYPE_STRING_NAME);
    string_destructor = variant_get_ptr_destructor(GDEXTENSION_VARIANT_TYPE_STRING);
    dictionary_destructor = variant_get_ptr_destructor(GDEXTENSION_VARIANT_TYPE_DICTIONARY);
    packed_byte_destructor = variant_get_ptr_destructor(GDEXTENSION_VARIANT_TYPE_PACKED_BYTE_ARRAY);
    dictionary_constructor = variant_get_ptr_constructor(GDEXTENSION_VARIANT_TYPE_DICTIONARY, 0);
    variant_from_int = get_variant_from_type(GDEXTENSION_VARIANT_TYPE_INT);
    variant_from_float = get_variant_from_type(GDEXTENSION_VARIANT_TYPE_FLOAT);
    variant_from_string = get_variant_from_type(GDEXTENSION_VARIANT_TYPE_STRING);
    variant_from_string_name = get_variant_from_type(GDEXTENSION_VARIANT_TYPE_STRING_NAME);
    variant_from_dictionary = get_variant_from_type(GDEXTENSION_VARIANT_TYPE_DICTIONARY);
    int_from_variant = get_variant_to_type(GDEXTENSION_VARIANT_TYPE_INT);
    string_from_variant = get_variant_to_type(GDEXTENSION_VARIANT_TYPE_STRING);
    packed_byte_from_variant = get_variant_to_type(GDEXTENSION_VARIANT_TYPE_PACKED_BYTE_ARRAY);

    sn_new(&size_name, "size");
    packed_byte_size = variant_get_ptr_builtin_method(GDEXTENSION_VARIANT_TYPE_PACKED_BYTE_ARRAY,
                                                      &size_name, PACKED_BYTE_ARRAY_SIZE_HASH);
    sn_free(&size_name);
    (void)object_destroy;
}

GDE_EXPORT GDExtensionBool punctim_library_init(GDExtensionInterfaceGetProcAddress p_get_proc_address,
                                                GDExtensionClassLibraryPtr p_library,
                                                GDExtensionInitialization *r_initialization)
{
    class_library = p_library;
    load_api(p_get_proc_address);
    r_initialization->initialize = initialize_module;
    r_initialization->deinitialize = deinitialize_module;
    r_initialization->userdata = NULL;
    r_initialization->minimum_initialization_level = GDEXTENSION_INITIALIZATION_SCENE;
    return 1;
}
