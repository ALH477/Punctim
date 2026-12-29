/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC. */
#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "PunctimSubsystem.generated.h"

UENUM(BlueprintType)
enum class EPunctimPolicy : uint8
{
	FamilySafe = 0,
	GameServer = 1,
	ChatCommunity = 2
};

USTRUCT(BlueprintType)
struct PUNCTIM_API FPunctimVerdict
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	int32 Severity = 0;

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	int32 Category = 0;

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	int32 RecommendedAction = 0;

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	bool bAutoEscalate = false;

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	bool bChildSafety = false;

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	FString PeerId;

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	FString Rationale;
};

USTRUCT(BlueprintType)
struct PUNCTIM_API FPunctimAudioEvent
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	int32 Kind = 0;

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	bool bVad = false;

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	float Rms = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	float ClipRatio = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "Punctim")
	FString PeerId;
};

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FPunctimVerdictSignature, const FPunctimVerdict&, Verdict);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FPunctimAudioSignature, const FPunctimAudioEvent&, Event);

UCLASS()
class PUNCTIM_API UPunctimSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	UFUNCTION(BlueprintCallable, Category = "Punctim")
	void SetPolicy(EPunctimPolicy Policy);

	UFUNCTION(BlueprintCallable, Category = "Punctim")
	FPunctimVerdict IngestText(const FString& PeerId, const FString& Text);

	UFUNCTION(BlueprintCallable, Category = "Punctim")
	FPunctimAudioEvent IngestPcm16(const FString& PeerId, const TArray<int32>& Samples, FPunctimVerdict& VerdictOut);

	UFUNCTION(BlueprintCallable, Category = "Punctim")
	int32 IngestOpusPacket(const FString& PeerId, const TArray<uint8>& Packet, FPunctimAudioEvent& EventOut, FPunctimVerdict& VerdictOut);

	UFUNCTION(BlueprintCallable, Category = "Punctim")
	FPunctimVerdict IngestFrame(const TArray<uint8>& Unit);

	UFUNCTION(BlueprintCallable, Category = "Punctim")
	FString GetCodecBackend() const;

	UPROPERTY(BlueprintAssignable, Category = "Punctim")
	FPunctimVerdictSignature OnVerdict;

	UPROPERTY(BlueprintAssignable, Category = "Punctim")
	FPunctimAudioSignature OnAudioFlagged;

private:
	void OpenNative();
	void CloseNative();
	static void HandleVerdict(const struct punctim_verdict_t* Verdict, void* User);
	static void HandleEvent(const struct punctim_audio_event_t* Event, void* User);

	void* Ctx = nullptr;
	void* Opus = nullptr;
	EPunctimPolicy CurrentPolicy = EPunctimPolicy::GameServer;
};
