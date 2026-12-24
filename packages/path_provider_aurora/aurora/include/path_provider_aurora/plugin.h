/*
 * SPDX-FileCopyrightText: Copyright 2024-2025 Open Mobile Platform LLC  <community@omp.ru>
 * SPDX-License-Identifier: BSD-3-Clause
 */
#ifndef FLUTTER_PLUGIN_PATH_PROVIDER_AURORA_PLUGIN_H_
#define FLUTTER_PLUGIN_PATH_PROVIDER_AURORA_PLUGIN_H_

#include <flutter_aurora/engine_api.h>

#ifdef PATH_PROVIDER_AURORA_IMPL
#define PATH_PROVIDER_AURORA_EXPORT __attribute__((visibility("default")))
#else
#define PATH_PROVIDER_AURORA_EXPORT
#endif

#if defined(__cplusplus)
extern "C" {
#endif

PATH_PROVIDER_AURORA_EXPORT void PathProviderAuroraPluginRegister(
    FlutterAuroraPluginContext* context);

#if defined(__cplusplus)
}  // extern "C"
#endif

#endif  // FLUTTER_PLUGIN_PATH_PROVIDER_AURORA_PLUGIN_H_
