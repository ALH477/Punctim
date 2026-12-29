// SPDX-License-Identifier: LGPL-3.0-only
// Copyright (C) 2026 DeMoD LLC.
//
// Drop this on a lobby GameObject. Point native plugins at libpunctim
// (Plugins/x86_64/libpunctim.so, punctim.dll, or libpunctim.dylib).

using DeMoD.Punctim;
using UnityEngine;

public class LobbyModerationExample : MonoBehaviour
{
    PunctimClient _client;

    void OnEnable()
    {
        _client = new PunctimClient(PunctimPolicy.FamilySafe);
        _client.VerdictEmitted += OnVerdict;
        _client.AudioFlagged += OnAudio;
        Debug.Log("Punctim codec backend: " + _client.CodecBackend);
    }

    void OnDisable()
    {
        if (_client == null)
            return;
        _client.VerdictEmitted -= OnVerdict;
        _client.AudioFlagged -= OnAudio;
        _client.Dispose();
        _client = null;
    }

    public void OnLobbyChat(string peerId, string text)
    {
        PunctimVerdict verdict = _client.IngestText(peerId, text);
        if (verdict.Category != (int)PunctimCategory.None)
            Debug.LogWarning($"chat {peerId}: {verdict.RationaleString}");
    }

    public void OnVoicePcm(string peerId, short[] pcm16)
    {
        _client.IngestPcm16(peerId, pcm16, out PunctimAudioEvent ev, out PunctimVerdict verdict);
        if (ev.Kind == (int)PunctimAudioKind.MicSpam)
            Debug.LogWarning($"mute {peerId}: mic spam rms={ev.Rms}");
        if (verdict.Category != (int)PunctimCategory.None)
            Debug.LogWarning($"voice verdict {peerId}: {verdict.RationaleString}");
    }

    public void OnVoiceOpus(string peerId, byte[] packet)
    {
        int rc = _client.IngestOpusPacket(peerId, packet, out _, out _);
        if (rc == PunctimNative.ErrUnsupported)
            Debug.Log("libpunctim was built without libopus; decode in the engine and call OnVoicePcm");
    }

    public void OnWireUnit(byte[] frameOrSuperPack)
    {
        _client.IngestFrame(frameOrSuperPack);
    }

    static void OnVerdict(PunctimVerdict verdict)
    {
        if (verdict.AutoEscalate != 0 || verdict.ChildSafety != 0)
            Debug.LogError($"escalate {verdict.PeerIdString}: {verdict.RationaleString}");
    }

    static void OnAudio(PunctimAudioEvent audioEvent)
    {
        if (audioEvent.Kind >= (int)PunctimAudioKind.Clipping)
            Debug.LogWarning($"audio {audioEvent.PeerIdString} kind={audioEvent.Kind}");
    }
}
