// SPDX-License-Identifier: LGPL-3.0-only
// Copyright (C) 2026 DeMoD LLC.

using System;
using System.Runtime.InteropServices;

#if UNITY_5_3_OR_NEWER
using AOT;
#endif

namespace DeMoD.Punctim
{
    /// <summary>
    /// High-level owner of a native punctim_ctx_t. Dispose to free the context.
    /// Callbacks are pinned for the lifetime of the client so the GC cannot
    /// collect the delegates while native code still holds the function pointers.
    /// </summary>
    public sealed class PunctimClient : IDisposable
    {
        readonly PunctimNative.VerdictCallback _verdictThunk;
        readonly PunctimNative.EventCallback _eventThunk;
        GCHandle _selfHandle;
        IntPtr _ctx;
        IntPtr _opus;
        bool _disposed;

        public event Action<PunctimVerdict> VerdictEmitted;
        public event Action<PunctimAudioEvent> AudioFlagged;

        public PunctimPolicy Policy { get; private set; }
        public bool OpusAvailable { get; private set; }

        public PunctimClient(PunctimPolicy policy = PunctimPolicy.GameServer, int opusSampleRate = 48000, int opusChannels = 1)
        {
            Policy = policy;
            _verdictThunk = OnNativeVerdict;
            _eventThunk = OnNativeEvent;
            _selfHandle = GCHandle.Alloc(this);
            OpenContext(policy);
            TryOpenOpus(opusSampleRate, opusChannels);
        }

        public string CodecBackend => PunctimNative.CodecBackend();

        public void SetPolicy(PunctimPolicy policy)
        {
            ThrowIfDisposed();
            if (policy == Policy && _ctx != IntPtr.Zero)
                return;
            CloseContext();
            Policy = policy;
            OpenContext(policy);
        }

        public PunctimVerdict IngestText(string peerId, string text)
        {
            ThrowIfDisposed();
            PunctimVerdict verdict = PunctimNative.NewVerdict();
            int rc = PunctimNative.punctim_ingest_text(
                _ctx, PunctimNative.Utf8Z(peerId), PunctimNative.Utf8Z(text), ref verdict);
            if (rc != 0)
                throw new InvalidOperationException("punctim_ingest_text failed");
            return verdict;
        }

        public void IngestPcm16(string peerId, short[] samples, out PunctimAudioEvent audioEvent, out PunctimVerdict verdict)
        {
            ThrowIfDisposed();
            if (samples == null)
                samples = Array.Empty<short>();
            audioEvent = PunctimNative.NewAudioEvent();
            verdict = PunctimNative.NewVerdict();
            int rc = PunctimNative.punctim_ingest_pcm16(
                _ctx, PunctimNative.Utf8Z(peerId), samples, (UIntPtr)samples.Length,
                ref audioEvent, ref verdict);
            if (rc != 0)
                throw new InvalidOperationException("punctim_ingest_pcm16 failed");
        }

        public int IngestOpusPacket(string peerId, byte[] packet, out PunctimAudioEvent audioEvent, out PunctimVerdict verdict)
        {
            ThrowIfDisposed();
            audioEvent = PunctimNative.NewAudioEvent();
            verdict = PunctimNative.NewVerdict();
            if (_opus == IntPtr.Zero)
                return PunctimNative.ErrUnsupported;
            UIntPtr len = packet == null ? UIntPtr.Zero : (UIntPtr)packet.Length;
            return PunctimNative.punctim_opus_ingest_packet(
                _opus, _ctx, PunctimNative.Utf8Z(peerId), packet, len, ref audioEvent, ref verdict);
        }

        public PunctimVerdict IngestFrame(byte[] unit)
        {
            ThrowIfDisposed();
            if (unit == null)
                throw new ArgumentNullException(nameof(unit));
            PunctimVerdict verdict = PunctimNative.NewVerdict();
            int rc = PunctimNative.punctim_ingest_unit(_ctx, unit, (UIntPtr)unit.Length, ref verdict);
            if (rc != 0)
                throw new InvalidOperationException("punctim_ingest_unit failed");
            return verdict;
        }

        public void Dispose()
        {
            if (_disposed)
                return;
            _disposed = true;
            if (_opus != IntPtr.Zero)
            {
                PunctimNative.punctim_opus_destroy(_opus);
                _opus = IntPtr.Zero;
            }
            CloseContext();
            if (_selfHandle.IsAllocated)
                _selfHandle.Free();
            GC.SuppressFinalize(this);
        }

        ~PunctimClient()
        {
            Dispose();
        }

        void OpenContext(PunctimPolicy policy)
        {
            _ctx = PunctimNative.punctim_ctx_create((int)policy);
            if (_ctx == IntPtr.Zero)
                throw new InvalidOperationException("punctim_ctx_create failed");
            IntPtr user = GCHandle.ToIntPtr(_selfHandle);
            PunctimNative.punctim_set_verdict_cb(_ctx, _verdictThunk, user);
            PunctimNative.punctim_set_event_cb(_ctx, _eventThunk, user);
        }

        void CloseContext()
        {
            if (_ctx == IntPtr.Zero)
                return;
            PunctimNative.punctim_set_verdict_cb(_ctx, null, IntPtr.Zero);
            PunctimNative.punctim_set_event_cb(_ctx, null, IntPtr.Zero);
            PunctimNative.punctim_ctx_destroy(_ctx);
            _ctx = IntPtr.Zero;
        }

        void TryOpenOpus(int sampleRate, int channels)
        {
            try
            {
                OpusAvailable = PunctimNative.punctim_opus_available() != 0;
                if (OpusAvailable)
                    _opus = PunctimNative.punctim_opus_create(sampleRate, channels);
            }
            catch (DllNotFoundException)
            {
                OpusAvailable = false;
            }
            catch (EntryPointNotFoundException)
            {
                OpusAvailable = false;
            }
        }

        void ThrowIfDisposed()
        {
            if (_disposed || _ctx == IntPtr.Zero)
                throw new ObjectDisposedException(nameof(PunctimClient));
        }

#if UNITY_5_3_OR_NEWER
        [MonoPInvokeCallback(typeof(PunctimNative.VerdictCallback))]
#endif
        static void OnNativeVerdict(ref PunctimVerdict verdict, IntPtr user)
        {
            PunctimClient client = ClientFromUser(user);
            client?.VerdictEmitted?.Invoke(verdict);
        }

#if UNITY_5_3_OR_NEWER
        [MonoPInvokeCallback(typeof(PunctimNative.EventCallback))]
#endif
        static void OnNativeEvent(ref PunctimAudioEvent audioEvent, IntPtr user)
        {
            PunctimClient client = ClientFromUser(user);
            client?.AudioFlagged?.Invoke(audioEvent);
        }

        static PunctimClient ClientFromUser(IntPtr user)
        {
            if (user == IntPtr.Zero)
                return null;
            GCHandle handle = GCHandle.FromIntPtr(user);
            return handle.Target as PunctimClient;
        }
    }
}
