// SPDX-License-Identifier: LGPL-3.0-only
// Copyright (C) 2026 DeMoD LLC.

using System.IO;
using UnrealBuildTool;

public class Punctim : ModuleRules
{
	public Punctim(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine"
		});

		string PluginRoot = Path.GetFullPath(Path.Combine(ModuleDirectory, "..", ".."));
		string RepoLib = Path.GetFullPath(Path.Combine(PluginRoot, "..", ".."));
		string ThirdParty = Path.Combine(PluginRoot, "ThirdParty");

		PublicIncludePaths.Add(Path.Combine(RepoLib, "include"));
		if (Directory.Exists(Path.Combine(ThirdParty, "include")))
			PublicIncludePaths.Add(Path.Combine(ThirdParty, "include"));

		if (Target.Platform == UnrealTargetPlatform.Win64)
		{
			string LibDir = Directory.Exists(Path.Combine(ThirdParty, "lib", "Win64"))
				? Path.Combine(ThirdParty, "lib", "Win64")
				: RepoLib;
			string ImportLib = Path.Combine(LibDir, "punctim.lib");
			if (File.Exists(ImportLib))
				PublicAdditionalLibraries.Add(ImportLib);
			string Dll = Path.Combine(LibDir, "punctim.dll");
			if (File.Exists(Dll))
			{
				PublicDelayLoadDLLs.Add("punctim.dll");
				RuntimeDependencies.Add("$(BinaryOutputDir)/punctim.dll", Dll);
			}
		}
		else if (Target.Platform == UnrealTargetPlatform.Linux)
		{
			string LibDir = Directory.Exists(Path.Combine(ThirdParty, "lib", "Linux"))
				? Path.Combine(ThirdParty, "lib", "Linux")
				: RepoLib;
			string So = Path.Combine(LibDir, "libpunctim.so");
			if (File.Exists(So))
			{
				PublicAdditionalLibraries.Add(So);
				RuntimeDependencies.Add("$(BinaryOutputDir)/libpunctim.so", So);
			}
			else
			{
				PublicAdditionalLibraries.Add(Path.Combine(RepoLib, "libpunctim.a"));
				PublicAdditionalLibraries.Add("m");
			}
		}
		else if (Target.Platform == UnrealTargetPlatform.Mac)
		{
			string LibDir = Directory.Exists(Path.Combine(ThirdParty, "lib", "Mac"))
				? Path.Combine(ThirdParty, "lib", "Mac")
				: RepoLib;
			PublicAdditionalLibraries.Add(Path.Combine(LibDir, "libpunctim.dylib"));
		}
	}
}
