[EN](README.md) | **RU** 

[Оригинальный README](https://github.com/baseflow/flutter-geolocator/tree/main/geolocator)

# Geolocator_aurora
Плагин для получения геопозиции на устройствах ОС Аврора. Плагин является реализацией [geolocator](https://pub.dev/packages/geolocator).

**Пример использования:**
```dart
return await Geolocator.getCurrentPosition();
```

## Содержание
- [Установка и сборка](#installation-and-assembly)
- [Подробное описание](#detailed-description)
- [Совместимость](#compatibility)
- [Правила использования и участие в разработке](#terms-of-use-and-participation)


<a name="installation-and-assembly"></a>
## Установка и сборка

Добавить плагин в зависимости целевого приложения в файле `pubspec.yaml`:

```yaml
dependencies:
  geolocator_aurora:
    git:
      url: https://developer.auroraos.ru/git/flutter/flutter-community-plugins/geolocator_aurora.git
      
```

И обновить зависимости:
```bash
flutter-aurora pub get
```

<a name="detailed-description"></a>
## Подробное описание

Плагин реализует все функции плагина [geolocator](https://pub.dev/packages/geolocator) без ограничений.

<a name="compatibility"></a>
## Совместимость
Приложение корректно работает начиная с 5.0.0 версии ОС Авроры. Также требуется flutter 3.32.7 или новее.


<a name="terms-of-use-and-participation"></a>
## Правила использования и участие в разработке

Исходный код проекта предоставляется по [лицензии](LICENSE.BSD-3-Clause.md), которая позволяет использовать его в сторонних приложениях.

Для участия в развитии проекта, пожалуйста, ознакомьтесь с [cоглашением участника](CONTRIBUTING.md).
Если Вы планируете присылать свой исходный код для включения в состав проекта, Вам понадобится принять [условия CLA](https://developer.auroraos.ru/git/wiki/-/wikis/CLA.ru).

Информация об участниках указана в файле [AUTHORS](AUTHORS.md).

[Кодекс поведения](CODE_OF_CONDUCT.md) —  это действующий набор правил компании «Открытая Мобильная Платформа», который информирует об ожиданиях по взаимодействию между членами сообщества при общении и работе над проектами.
