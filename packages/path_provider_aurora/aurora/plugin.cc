/*
 * SPDX-FileCopyrightText: Copyright 2024-2025 Open Mobile Platform LLC  <community@omp.ru>
 * SPDX-License-Identifier: BSD-3-Clause
 */
#include <client_wrapper/basic_plugin.h>
#include <client_wrapper/plugin_registrar.h>
#include <client_wrapper/application_wrapper.h>

#include <path_provider_aurora/plugin.h>

namespace {

namespace Methods {
  constexpr auto CacheLocation = "getCacheLocation";
  constexpr auto AppDataLocation = "getAppDataLocation";
  constexpr auto DocumentsLocation = "getDocumentsLocation";
  constexpr auto DownloadLocation = "getDownloadLocation";
  constexpr auto MusicLocation = "getMusicLocation";
  constexpr auto PicturesLocation = "getPicturesLocation";
  constexpr auto MoviesLocation = "getMoviesLocation";
  constexpr auto LibraryLocation = "getLibraryLocation";
}  // namespace Methods


class PathProviderAuroraPlugin final : public cw::BasicPlugin<> {
 public:
  // Creates a plugin that communicates on the given channel.
  PathProviderAuroraPlugin(cw::PluginRegistrar* registrar);

 private:
  // Called when a method is called on |channel_|;
  Result HandleMethodCall(const std::string& name, const cw::EncodableValue* arguments) final;

  cw::ApplicationWrapper* app_ = nullptr;
};

PathProviderAuroraPlugin::PathProviderAuroraPlugin(cw::PluginRegistrar* registrar)
    : cw::BasicPlugin<>("path_provider_aurora", registrar->messenger()),
      app_(registrar->app()) {}

PathProviderAuroraPlugin::Result PathProviderAuroraPlugin::HandleMethodCall(
    const std::string& name,
    const cw::EncodableValue* /*arguments*/) {
  using Directory = cw::ApplicationWrapper::DirectoryType;
  if (name == Methods::CacheLocation) {
    return Result(app_->GetPath(Directory::AppLocalCache).string());
  }
  if (name == Methods::AppDataLocation) {
    return Result(app_->GetPath(Directory::AppLocalData).string());
  }
  if (name == Methods::DocumentsLocation) {
    return Result(app_->GetPath(Directory::Documents).string());
  }
  if (name == Methods::DownloadLocation) {
    return Result(app_->GetPath(Directory::Download).string());
  }
  if (name == Methods::MusicLocation) {
    return Result(app_->GetPath(Directory::Music).string());
  }
  if (name == Methods::PicturesLocation) {
    return Result(app_->GetPath(Directory::Pictures).string());
  }
  if (name == Methods::MoviesLocation) {
    return Result(app_->GetPath(Directory::Movies).string());
  }
  if (name == Methods::LibraryLocation) {
    return Result(app_->GetPath(Directory::BundleLib).string());
  }
  return Result(cw::NotImplemented());
}

} // namespace

void PathProviderAuroraPluginRegister(FlutterAuroraPluginContext* context) {
  cw::PluginRegistrarManager::Register<PathProviderAuroraPlugin>(context);
}
