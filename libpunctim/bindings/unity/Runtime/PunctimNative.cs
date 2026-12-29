// SPDX-License-Identifier: LGPL-3.0-only
// Copyright (C) 2026 DeMoD LLC.
//
// P/Invoke surface for libpunctim. Struct layouts match punctim.h byte-for-byte
// on every LP64 / ILP32 platform the C ABI lock test covers.

using System;
using System.Runtime.InteropServices;
using System.Text;

namespace DeMoD.Punctim
{
    public enum PunctimPolicy
    {
        FamilySafe = 0,
        GameServer = 1,
        ChatCommunity = 2
    }

    public enum PunctimSeverity
    {
        Info = 0,
        Warn = 1,
        High = 2,
        Critical = 3
    }

    public enum PunctimCategory
    {
        None = 0,
        Pii = 1,
        OffPlatform = 2,
        ChildSafety = 3,
        Harassment = 4,
        Explicit = 5,
        Scam = 6,
        Impersonation = 7,
        Flood = 8,
        Replay = 9,
        SeqGap = 10,
        Tamper = 11,
        AudioFlood = 12,
        Spam = 13
    }

    public enum PunctimAction
    {
        Allow = 0,
        Log = 1,
        Warn = 2,
        RateLimit = 3,
        Mute = 4,
        Kick = 5,
        Quarantine = 6,
        EscalateHuman = 7
    }

    public enum PunctimAudioKind
    {
        Silence = 0,
        Voice = 1,
        Clipping = 2,
        MicSpam = 3
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct PunctimVerdict
    {
        public int Severity;
        public int Category;
        public int RecommendedAction;
        public int AutoEscalate;
        public int ChildSafety;

        [MarshalAs(UnmanagedType.ByValArray, SizeConst = PunctimNative.PeerIdMax)]
        public byte[] PeerId;

        [MarshalAs(UnmanagedType.ByValArray, SizeConst = PunctimNative.RationaleMax)]
        public byte[] Rationale;

        public string PeerIdString => PunctimNative.Utf8Z(PeerId);
        public string RationaleString => PunctimNative.Utf8Z(Rationale);
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct PunctimAudioEvent
    {
        public int Kind;
        public int Vad;
        public float Rms;
        public float ClipRatio;

        [MarshalAs(UnmanagedType.ByValArray, SizeConst = PunctimNative.PeerIdMax)]
        public byte[] PeerId;

        public string PeerIdString => PunctimNative.Utf8Z(PeerId);
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct PunctimFrame
    {
        public byte Verdict;
        public byte FrameType;
        public ushort Seq;
        public ushort Src;
        public ushort Dst;
        public uint TsUs;

        [MarshalAs(UnmanagedType.ByValArray, SizeConst = 4)]
        public byte[] Payload;
    }

    public static class PunctimNative
    {
        public const string LibraryName = "punctim";
        public const int FrameLen = 17;
        public const int SuperLen = 32;
        public const int PeerIdMax = 64;
        public const int RationaleMax = 192;
        public const int VerdictSize = 276;
        public const int AudioEventSize = 80;
        public const int FrameSize = 16;

        public const int Ok = 0;
        public const int ErrInvalid = -1;
        public const int ErrUnsupported = -2;
        public const int ErrDecode = -3;

        [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
        public delegate void VerdictCallback(ref PunctimVerdict verdict, IntPtr user);

        [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
        public delegate void EventCallback(ref PunctimAudioEvent audioEvent, IntPtr user);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr punctim_ctx_create(int policy);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void punctim_ctx_destroy(IntPtr ctx);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_ctx_policy(IntPtr ctx);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr punctim_codec_backend();

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_set_verdict_cb(IntPtr ctx, VerdictCallback cb, IntPtr user);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_set_event_cb(IntPtr ctx, EventCallback cb, IntPtr user);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_frame_encode(
            byte frameType, ushort seq, ushort src, ushort dst,
            byte[] payload, uint tsUs, byte[] output);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_frame_decode(byte[] input, out PunctimFrame decoded);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_superpack_encode(byte[] a, byte[] b, byte[] output);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_superpack_decode(byte[] input, byte[] a, byte[] b);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_ingest_unit(
            IntPtr ctx, byte[] buf, UIntPtr len, ref PunctimVerdict output);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_ingest_text(
            IntPtr ctx, byte[] peerId, byte[] text, ref PunctimVerdict output);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_ingest_pcm16(
            IntPtr ctx, byte[] peerId, short[] samples, UIntPtr nsamples,
            ref PunctimAudioEvent eventOut, ref PunctimVerdict verdictOut);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_opus_available();

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr punctim_opus_create(int sampleRate, int channels);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void punctim_opus_destroy(IntPtr dec);

        [DllImport(LibraryName, CallingConvention = CallingConvention.Cdecl)]
        public static extern int punctim_opus_ingest_packet(
            IntPtr dec, IntPtr ctx, byte[] peerId, byte[] packet, UIntPtr packetLen,
            ref PunctimAudioEvent eventOut, ref PunctimVerdict verdictOut);

        public static string CodecBackend()
        {
            IntPtr p = punctim_codec_backend();
            return p == IntPtr.Zero ? "" : Marshal.PtrToStringAnsi(p);
        }

        public static byte[] Utf8Z(string value)
        {
            byte[] raw = Encoding.UTF8.GetBytes(value ?? "");
            byte[] z = new byte[raw.Length + 1];
            Buffer.BlockCopy(raw, 0, z, 0, raw.Length);
            return z;
        }

        public static string Utf8Z(byte[] raw)
        {
            if (raw == null || raw.Length == 0)
                return "";
            int n = Array.IndexOf(raw, (byte)0);
            if (n < 0)
                n = raw.Length;
            return Encoding.UTF8.GetString(raw, 0, n);
        }

        public static PunctimVerdict NewVerdict()
        {
            return new PunctimVerdict
            {
                PeerId = new byte[PeerIdMax],
                Rationale = new byte[RationaleMax]
            };
        }

        public static PunctimAudioEvent NewAudioEvent()
        {
            return new PunctimAudioEvent { PeerId = new byte[PeerIdMax] };
        }
    }
}
