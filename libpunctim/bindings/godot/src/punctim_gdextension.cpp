/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * Optional godot-cpp wrapper. Build with GODOT_CPP pointing at a godot-cpp
 * checkout. The default Makefile target uses the C GDExtension instead.
 */
#include "punctim.h"
#include "punctim_opus.h"

#include <cstring>

#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/dictionary.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

using namespace godot;

class PunctimModerator : public RefCounted {
    GDCLASS(PunctimModerator, RefCounted);

    punctim_ctx_t *ctx = nullptr;
    punctim_opus_t *opus = nullptr;
    int policy = PUNCTIM_POLICY_GAME_SERVER;

    Dictionary verdict_dict(const punctim_verdict_t &v) const
    {
        Dictionary d;
        d["severity"] = v.severity;
        d["category"] = v.category;
        d["recommended_action"] = v.recommended_action;
        d["auto_escalate"] = v.auto_escalate;
        d["child_safety"] = v.child_safety;
        d["peer_id"] = String::utf8(v.peer_id);
        d["rationale"] = String::utf8(v.rationale);
        return d;
    }

protected:
    static void _bind_methods()
    {
        ClassDB::bind_method(D_METHOD("set_policy", "policy"), &PunctimModerator::set_policy);
        ClassDB::bind_method(D_METHOD("ingest_text", "peer_id", "text"), &PunctimModerator::ingest_text);
        ClassDB::bind_method(D_METHOD("ingest_pcm16", "peer_id", "pcm16"), &PunctimModerator::ingest_pcm16);
        ClassDB::bind_method(D_METHOD("ingest_frame", "unit"), &PunctimModerator::ingest_frame);
        ADD_SIGNAL(MethodInfo("verdict_emitted", PropertyInfo(Variant::DICTIONARY, "verdict")));
        ADD_SIGNAL(MethodInfo("audio_flagged", PropertyInfo(Variant::DICTIONARY, "event")));
    }

public:
    PunctimModerator()
    {
        ctx = punctim_ctx_create(PUNCTIM_POLICY_GAME_SERVER);
        if (punctim_opus_available())
            opus = punctim_opus_create(48000, 1);
    }

    ~PunctimModerator()
    {
        if (opus)
            punctim_opus_destroy(opus);
        if (ctx)
            punctim_ctx_destroy(ctx);
    }

    void set_policy(int64_t next)
    {
        if (next < 0 || next > 2)
            next = PUNCTIM_POLICY_GAME_SERVER;
        if (ctx)
            punctim_ctx_destroy(ctx);
        policy = (int)next;
        ctx = punctim_ctx_create((punctim_policy_t)policy);
    }

    Dictionary ingest_text(const String &peer_id, const String &text)
    {
        punctim_verdict_t v;
        CharString peer = peer_id.utf8();
        CharString body = text.utf8();
        memset(&v, 0, sizeof(v));
        if (ctx)
            punctim_ingest_text(ctx, peer.get_data(), body.get_data(), &v);
        Dictionary d = verdict_dict(v);
        if (v.category != PUNCTIM_CAT_NONE)
            emit_signal("verdict_emitted", d);
        return d;
    }

    Dictionary ingest_pcm16(const String &peer_id, const PackedByteArray &pcm16)
    {
        punctim_audio_event_t ev;
        punctim_verdict_t v;
        CharString peer = peer_id.utf8();
        const int16_t *samples = reinterpret_cast<const int16_t *>(pcm16.ptr());
        size_t nsamples = (size_t)pcm16.size() / 2;
        memset(&ev, 0, sizeof(ev));
        memset(&v, 0, sizeof(v));
        if (ctx)
            punctim_ingest_pcm16(ctx, peer.get_data(), samples, nsamples, &ev, &v);
        Dictionary d;
        d["kind"] = ev.kind;
        d["vad"] = ev.vad;
        d["rms"] = ev.rms;
        d["clip_ratio"] = ev.clip_ratio;
        d["peer_id"] = String::utf8(ev.peer_id);
        d["severity"] = v.severity;
        d["category"] = v.category;
        d["recommended_action"] = v.recommended_action;
        d["rationale"] = String::utf8(v.rationale);
        emit_signal("audio_flagged", d);
        if (v.category != PUNCTIM_CAT_NONE)
            emit_signal("verdict_emitted", verdict_dict(v));
        return d;
    }

    Dictionary ingest_frame(const PackedByteArray &unit)
    {
        punctim_verdict_t v;
        memset(&v, 0, sizeof(v));
        if (ctx)
            punctim_ingest_unit(ctx, unit.ptr(), (size_t)unit.size(), &v);
        Dictionary d = verdict_dict(v);
        if (v.category != PUNCTIM_CAT_NONE)
            emit_signal("verdict_emitted", d);
        return d;
    }
};

void initialize_punctim_module(ModuleInitializationLevel level)
{
    if (level != MODULE_INITIALIZATION_LEVEL_SCENE)
        return;
    ClassDB::register_class<PunctimModerator>();
}

void uninitialize_punctim_module(ModuleInitializationLevel level)
{
    (void)level;
}

extern "C" GDExtensionBool GDE_EXPORT punctim_library_init(
    GDExtensionInterfaceGetProcAddress get_proc,
    GDExtensionClassLibraryPtr library,
    GDExtensionInitialization *init)
{
    GDExtensionBinding::InitObject init_obj(get_proc, library, init);
    init_obj.register_initializer(initialize_punctim_module);
    init_obj.register_terminator(uninitialize_punctim_module);
    init_obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);
    return init_obj.init();
}
