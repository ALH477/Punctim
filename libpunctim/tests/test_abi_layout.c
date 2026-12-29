/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * ABI layout lock for every public struct/enum in punctim.h.
 * Unity, Godot, Unreal, and the Python ctypes bridge all assume these sizes.
 */
#include "punctim.h"
#include "punctim_opus.h"

#include <stddef.h>
#include <stdio.h>

static int g_fails;

static void expect_eq(size_t got, size_t want, const char *msg)
{
    if (got != want) {
        fprintf(stderr, "FAIL: %s (got %zu want %zu)\n", msg, got, want);
        g_fails++;
    }
}

static void expect_int(int got, int want, const char *msg)
{
    if (got != want) {
        fprintf(stderr, "FAIL: %s (got %d want %d)\n", msg, got, want);
        g_fails++;
    }
}

int main(void)
{
    printf("PUNCTIM_FRAME_LEN=%d\n", PUNCTIM_FRAME_LEN);
    printf("PUNCTIM_SUPER_LEN=%d\n", PUNCTIM_SUPER_LEN);
    printf("PUNCTIM_PEER_ID_MAX=%d\n", PUNCTIM_PEER_ID_MAX);
    printf("PUNCTIM_RATIONALE_MAX=%d\n", PUNCTIM_RATIONALE_MAX);
    printf("sizeof(punctim_policy_t)=%zu\n", sizeof(punctim_policy_t));
    printf("sizeof(punctim_severity_t)=%zu\n", sizeof(punctim_severity_t));
    printf("sizeof(punctim_category_t)=%zu\n", sizeof(punctim_category_t));
    printf("sizeof(punctim_action_t)=%zu\n", sizeof(punctim_action_t));
    printf("sizeof(punctim_audio_kind_t)=%zu\n", sizeof(punctim_audio_kind_t));
    printf("sizeof(punctim_verdict_t)=%zu\n", sizeof(punctim_verdict_t));
    printf("sizeof(punctim_audio_event_t)=%zu\n", sizeof(punctim_audio_event_t));
    printf("sizeof(punctim_frame_t)=%zu\n", sizeof(punctim_frame_t));
    printf("offsetof(verdict.severity)=%zu\n", offsetof(punctim_verdict_t, severity));
    printf("offsetof(verdict.category)=%zu\n", offsetof(punctim_verdict_t, category));
    printf("offsetof(verdict.recommended_action)=%zu\n",
           offsetof(punctim_verdict_t, recommended_action));
    printf("offsetof(verdict.auto_escalate)=%zu\n", offsetof(punctim_verdict_t, auto_escalate));
    printf("offsetof(verdict.child_safety)=%zu\n", offsetof(punctim_verdict_t, child_safety));
    printf("offsetof(verdict.peer_id)=%zu\n", offsetof(punctim_verdict_t, peer_id));
    printf("offsetof(verdict.rationale)=%zu\n", offsetof(punctim_verdict_t, rationale));
    printf("offsetof(audio.kind)=%zu\n", offsetof(punctim_audio_event_t, kind));
    printf("offsetof(audio.vad)=%zu\n", offsetof(punctim_audio_event_t, vad));
    printf("offsetof(audio.rms)=%zu\n", offsetof(punctim_audio_event_t, rms));
    printf("offsetof(audio.clip_ratio)=%zu\n", offsetof(punctim_audio_event_t, clip_ratio));
    printf("offsetof(audio.peer_id)=%zu\n", offsetof(punctim_audio_event_t, peer_id));
    printf("offsetof(frame.verdict)=%zu\n", offsetof(punctim_frame_t, verdict));
    printf("offsetof(frame.frame_type)=%zu\n", offsetof(punctim_frame_t, frame_type));
    printf("offsetof(frame.seq)=%zu\n", offsetof(punctim_frame_t, seq));
    printf("offsetof(frame.src)=%zu\n", offsetof(punctim_frame_t, src));
    printf("offsetof(frame.dst)=%zu\n", offsetof(punctim_frame_t, dst));
    printf("offsetof(frame.ts_us)=%zu\n", offsetof(punctim_frame_t, ts_us));
    printf("offsetof(frame.payload)=%zu\n", offsetof(punctim_frame_t, payload));

    expect_int(PUNCTIM_FRAME_LEN, 17, "FRAME_LEN");
    expect_int(PUNCTIM_SUPER_LEN, 32, "SUPER_LEN");
    expect_int(PUNCTIM_PEER_ID_MAX, 64, "PEER_ID_MAX");
    expect_int(PUNCTIM_RATIONALE_MAX, 192, "RATIONALE_MAX");

    expect_int(PUNCTIM_POLICY_FAMILY_SAFE, 0, "policy family-safe");
    expect_int(PUNCTIM_POLICY_GAME_SERVER, 1, "policy game-server");
    expect_int(PUNCTIM_POLICY_CHAT_COMMUNITY, 2, "policy chat-community");
    expect_int(PUNCTIM_SEV_INFO, 0, "sev info");
    expect_int(PUNCTIM_SEV_WARN, 1, "sev warn");
    expect_int(PUNCTIM_SEV_HIGH, 2, "sev high");
    expect_int(PUNCTIM_SEV_CRITICAL, 3, "sev critical");
    expect_int(PUNCTIM_CAT_NONE, 0, "cat none");
    expect_int(PUNCTIM_CAT_SPAM, 13, "cat spam");
    expect_int(PUNCTIM_ACT_ALLOW, 0, "act allow");
    expect_int(PUNCTIM_ACT_ESCALATE_HUMAN, 7, "act escalate");
    expect_int(PUNCTIM_AUDIO_SILENCE, 0, "audio silence");
    expect_int(PUNCTIM_AUDIO_MIC_SPAM, 3, "audio mic spam");

    expect_eq(sizeof(punctim_policy_t), 4, "sizeof policy");
    expect_eq(sizeof(punctim_severity_t), 4, "sizeof severity");
    expect_eq(sizeof(punctim_category_t), 4, "sizeof category");
    expect_eq(sizeof(punctim_action_t), 4, "sizeof action");
    expect_eq(sizeof(punctim_audio_kind_t), 4, "sizeof audio kind");

    expect_eq(sizeof(punctim_verdict_t), 276, "sizeof verdict");
    expect_eq(offsetof(punctim_verdict_t, severity), 0, "verdict.severity");
    expect_eq(offsetof(punctim_verdict_t, category), 4, "verdict.category");
    expect_eq(offsetof(punctim_verdict_t, recommended_action), 8, "verdict.action");
    expect_eq(offsetof(punctim_verdict_t, auto_escalate), 12, "verdict.escalate");
    expect_eq(offsetof(punctim_verdict_t, child_safety), 16, "verdict.child");
    expect_eq(offsetof(punctim_verdict_t, peer_id), 20, "verdict.peer_id");
    expect_eq(offsetof(punctim_verdict_t, rationale), 84, "verdict.rationale");

    expect_eq(sizeof(punctim_audio_event_t), 80, "sizeof audio");
    expect_eq(offsetof(punctim_audio_event_t, kind), 0, "audio.kind");
    expect_eq(offsetof(punctim_audio_event_t, vad), 4, "audio.vad");
    expect_eq(offsetof(punctim_audio_event_t, rms), 8, "audio.rms");
    expect_eq(offsetof(punctim_audio_event_t, clip_ratio), 12, "audio.clip");
    expect_eq(offsetof(punctim_audio_event_t, peer_id), 16, "audio.peer_id");

    expect_eq(sizeof(punctim_frame_t), 16, "sizeof frame");
    expect_eq(offsetof(punctim_frame_t, verdict), 0, "frame.verdict");
    expect_eq(offsetof(punctim_frame_t, frame_type), 1, "frame.frame_type");
    expect_eq(offsetof(punctim_frame_t, seq), 2, "frame.seq");
    expect_eq(offsetof(punctim_frame_t, src), 4, "frame.src");
    expect_eq(offsetof(punctim_frame_t, dst), 6, "frame.dst");
    expect_eq(offsetof(punctim_frame_t, ts_us), 8, "frame.ts_us");
    expect_eq(offsetof(punctim_frame_t, payload), 12, "frame.payload");

    expect_eq(sizeof(punctim_verdict_cb), sizeof(void *), "verdict cb ptr");
    expect_eq(sizeof(punctim_event_cb), sizeof(void *), "event cb ptr");
    expect_eq(sizeof(punctim_ctx_t *), sizeof(void *), "ctx ptr");

    expect_int(PUNCTIM_OK, 0, "opus ok");
    expect_int(PUNCTIM_ERR_UNSUPPORTED, -2, "opus unsupported");
    expect_int(PUNCTIM_OPUS_MAX_FRAME, 5760, "opus max frame");

    if (g_fails) {
        fprintf(stderr, "%d ABI checks failed\n", g_fails);
        return 1;
    }
    printf("libpunctim ABI layout: ok\n");
    return 0;
}
