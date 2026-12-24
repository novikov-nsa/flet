**EN** | [RU](README.ru.md)

[Original README](https://github.com/baseflow/flutter-geolocator/tree/main/geolocator)

# Geolocator_aurora
A Flutter geolocation plugin. The plugin is an implementation [geolocator](https://pub.dev/packages/geolocator).

**Usage example:**
```dart
return await Geolocator.getCurrentPosition();
```


## Contents
- [Installation and build](#installation-and-assembly)
- [Detailed description](#detailed-description)
- [Compatibility](#compatibility)
- [Terms of use and participation in development](#terms-of-use-and-participation)


<a name="installation-and-assembly"></a>
## Installation and build

Add the plugin depending on the target application in the `pubspec.yaml` file:

```yaml
dependencies:
  geolocator_aurora:
    git:
      url: https://gitlab.com/omprussia/flutter/flutter-community-plugins/geolocator_aurora.git
```

And update the dependencies:
```bash
flutter-aurora pub get
```


<a name="detailed-description"></a>
## Detailed description

The plugin implements all the functions of the [geolocator](https://pub.dev/packages/geolocator ) plugin, with some issues. It uses only satellites.

<a name="compatibility"></a>
## Compatibility
The application has been working correctly since the 5.0.0 version of the Aurora OS. Also requires flutter 3.32.7 or newer.


<a name="terms-of-use-and-participation"></a>
## Terms of Use and Participation

The source code of the project is provided under
[the license](LICENSE.BSD-3-Clause.md),
that allows it to be used in third-party applications.

To participate in the development of the project, please read the [contributor agreement](CONTRIBUTING.md).
If you plan to contribute your own source code to the project, you will need to accept the [CLA agreement](https://developer.auroraos.ru/git/wiki/-/wikis/CLA.ru).

For information about contributors see [AUTHORS](AUTHORS.md).

[Code of conduct](CODE_OF_CONDUCT.md) is a current set of rules
of the Open Mobile Platform which informs you how we expect
the members of the community will interact while contributing and communicating.
