# SPDX-License-Identifier: LGPL-3.0-only
# Copyright (C) 2026 DeMoD LLC.
#
# Drop-in GDScript usage. Copy punctim.gdextension and the built
# libpunctim_godot.so into res://addons/punctim/, then attach this script.

extends Node

var moderator: PunctimModerator

func _ready() -> void:
	moderator = PunctimModerator.new()
	moderator.set_policy(0) # FAMILY_SAFE
	moderator.verdict_emitted.connect(_on_verdict)
	moderator.audio_flagged.connect(_on_audio)

func on_lobby_chat(peer_id: String, text: String) -> void:
	var verdict: Dictionary = moderator.ingest_text(peer_id, text)
	if int(verdict.get("category", 0)) != 0:
		print("chat ", peer_id, ": ", verdict.get("rationale", ""))

func on_voice_pcm16(peer_id: String, pcm16_le: PackedByteArray) -> void:
	moderator.ingest_pcm16(peer_id, pcm16_le)

func on_wire_unit(unit: PackedByteArray) -> void:
	moderator.ingest_frame(unit)

func _on_verdict(verdict: Dictionary) -> void:
	if int(verdict.get("auto_escalate", 0)) != 0 or int(verdict.get("child_safety", 0)) != 0:
		push_error("escalate %s: %s" % [verdict.get("peer_id", ""), verdict.get("rationale", "")])

func _on_audio(event: Dictionary) -> void:
	if int(event.get("kind", 0)) >= 2:
		push_warning("audio %s kind=%s" % [event.get("peer_id", ""), event.get("kind", 0)])
