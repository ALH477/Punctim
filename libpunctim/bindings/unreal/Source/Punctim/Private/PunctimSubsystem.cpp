// SPDX-License-Identifier: LGPL-3.0-only
// Copyright (C) 2026 DeMoD LLC.

#include "PunctimSubsystem.h"

#include "Misc/ScopeLock.h"

THIRD_PARTY_INCLUDES_START
#include "punctim.h"
#include "punctim_opus.h"
THIRD_PARTY_INCLUDES_END

namespace
{
FPunctimVerdict ToUeVerdict(const punctim_verdict_t& In)
{
	FPunctimVerdict Out;
	Out.Severity = In.severity;
	Out.Category = In.category;
	Out.RecommendedAction = In.recommended_action;
	Out.bAutoEscalate = In.auto_escalate != 0;
	Out.bChildSafety = In.child_safety != 0;
	Out.PeerId = UTF8_TO_TCHAR(In.peer_id);
	Out.Rationale = UTF8_TO_TCHAR(In.rationale);
	return Out;
}

FPunctimAudioEvent ToUeEvent(const punctim_audio_event_t& In)
{
	FPunctimAudioEvent Out;
	Out.Kind = In.kind;
	Out.bVad = In.vad != 0;
	Out.Rms = In.rms;
	Out.ClipRatio = In.clip_ratio;
	Out.PeerId = UTF8_TO_TCHAR(In.peer_id);
	return Out;
}
}

void UPunctimSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	OpenNative();
}

void UPunctimSubsystem::Deinitialize()
{
	CloseNative();
	Super::Deinitialize();
}

void UPunctimSubsystem::OpenNative()
{
	CloseNative();
	punctim_ctx_t* Native = punctim_ctx_create(static_cast<punctim_policy_t>(CurrentPolicy));
	Ctx = Native;
	if (Native)
	{
		punctim_set_verdict_cb(Native, &UPunctimSubsystem::HandleVerdict, this);
		punctim_set_event_cb(Native, &UPunctimSubsystem::HandleEvent, this);
	}
	if (punctim_opus_available())
		Opus = punctim_opus_create(48000, 1);
}

void UPunctimSubsystem::CloseNative()
{
	if (Opus)
	{
		punctim_opus_destroy(static_cast<punctim_opus_t*>(Opus));
		Opus = nullptr;
	}
	if (Ctx)
	{
		punctim_ctx_t* Native = static_cast<punctim_ctx_t*>(Ctx);
		punctim_set_verdict_cb(Native, nullptr, nullptr);
		punctim_set_event_cb(Native, nullptr, nullptr);
		punctim_ctx_destroy(Native);
		Ctx = nullptr;
	}
}

void UPunctimSubsystem::SetPolicy(EPunctimPolicy Policy)
{
	CurrentPolicy = Policy;
	OpenNative();
}

FPunctimVerdict UPunctimSubsystem::IngestText(const FString& PeerId, const FString& Text)
{
	punctim_verdict_t Native;
	FMemory::Memzero(Native);
	if (Ctx)
	{
		punctim_ingest_text(static_cast<punctim_ctx_t*>(Ctx), TCHAR_TO_UTF8(*PeerId),
			TCHAR_TO_UTF8(*Text), &Native);
	}
	return ToUeVerdict(Native);
}

FPunctimAudioEvent UPunctimSubsystem::IngestPcm16(const FString& PeerId, const TArray<int32>& Samples,
	FPunctimVerdict& VerdictOut)
{
	punctim_audio_event_t Event;
	punctim_verdict_t Verdict;
	TArray<int16> Pcm;
	FMemory::Memzero(Event);
	FMemory::Memzero(Verdict);
	Pcm.Reserve(Samples.Num());
	for (int32 Sample : Samples)
		Pcm.Add(static_cast<int16>(FMath::Clamp(Sample, -32768, 32767)));
	if (Ctx)
	{
		punctim_ingest_pcm16(static_cast<punctim_ctx_t*>(Ctx), TCHAR_TO_UTF8(*PeerId),
			Pcm.GetData(), static_cast<size_t>(Pcm.Num()), &Event, &Verdict);
	}
	VerdictOut = ToUeVerdict(Verdict);
	return ToUeEvent(Event);
}

int32 UPunctimSubsystem::IngestOpusPacket(const FString& PeerId, const TArray<uint8>& Packet,
	FPunctimAudioEvent& EventOut, FPunctimVerdict& VerdictOut)
{
	punctim_audio_event_t Event;
	punctim_verdict_t Verdict;
	FMemory::Memzero(Event);
	FMemory::Memzero(Verdict);
	if (!Opus || !Ctx)
		return PUNCTIM_ERR_UNSUPPORTED;
	const int32 Rc = punctim_opus_ingest_packet(static_cast<punctim_opus_t*>(Opus),
		static_cast<punctim_ctx_t*>(Ctx), TCHAR_TO_UTF8(*PeerId), Packet.GetData(),
		static_cast<size_t>(Packet.Num()), &Event, &Verdict);
	EventOut = ToUeEvent(Event);
	VerdictOut = ToUeVerdict(Verdict);
	return Rc;
}

FPunctimVerdict UPunctimSubsystem::IngestFrame(const TArray<uint8>& Unit)
{
	punctim_verdict_t Native;
	FMemory::Memzero(Native);
	if (Ctx)
	{
		punctim_ingest_unit(static_cast<punctim_ctx_t*>(Ctx), Unit.GetData(),
			static_cast<size_t>(Unit.Num()), &Native);
	}
	return ToUeVerdict(Native);
}

FString UPunctimSubsystem::GetCodecBackend() const
{
	const char* Backend = punctim_codec_backend();
	return Backend ? UTF8_TO_TCHAR(Backend) : FString();
}

void UPunctimSubsystem::HandleVerdict(const punctim_verdict_t* Verdict, void* User)
{
	UPunctimSubsystem* Self = static_cast<UPunctimSubsystem*>(User);
	if (!Self || !Verdict)
		return;
	Self->OnVerdict.Broadcast(ToUeVerdict(*Verdict));
}

void UPunctimSubsystem::HandleEvent(const punctim_audio_event_t* Event, void* User)
{
	UPunctimSubsystem* Self = static_cast<UPunctimSubsystem*>(User);
	if (!Self || !Event)
		return;
	Self->OnAudioFlagged.Broadcast(ToUeEvent(*Event));
}
