/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC. */
#pragma once

#include "Modules/ModuleManager.h"

class FPunctimModule : public IModuleInterface
{
public:
	virtual void StartupModule() override;
	virtual void ShutdownModule() override;
};
