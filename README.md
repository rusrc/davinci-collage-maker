# Collage Maker

Отдельное приложение Windows. Собирает бумажный коллаж длительностью до 60 секунд в 1920×1080 при 30 или 60 fps и сохраняет редактируемую композицию Fusion.

## Запуск

```powershell
python -m pip install -r requirements.txt
python davinic_collage_maker.py
```

В колонке **«Эффекты»** при запуске выбран **«Фото внахлёст» (Photo Stack)**. Демо с бумагой, фотографиями и чайкой загружается из `demo/photo_stack/`, поэтому оно доступно сразу после клонирования проекта. Нажми «Воспроизвести», чтобы увидеть движение. Через «Заменить» можно выбрать свои JPG и PNG из любой папки. Карточки подгоняются автоматически, а прозрачный персонаж или предмет получает светлую окантовку.

Меню **RU / EN** рядом с FPS переключает язык приложения без перезапуска. На первом запуске выбран русский. Последний выбранный язык сохраняется на этом ПК.

Галочка **«Живой фон»** под выбором бумаги включает покадровую смену трёх состояний одной текстуры. Особенно хорошо эффект виден на `assets/paper-ivory-crumpled.png`. Галочка применяется к превью и следующему экспорту `.comp`.

Вверху «Источников» можно ввести заголовок и выбрать шрифт. Заголовок появляется после персонажа и экспортируется отдельным прозрачным слоем с анимацией. Пустое поле даёт композицию без заголовка. Пять встроенных шрифтов и их лицензии лежат в `fonts/`.

**Скорость появления** меняет темп анимации. **Длительность** задаёт длину всего клипа с точностью до 0,1 секунды. Рядом с каждой фотографией и персонажем есть поле **«Размер, %»**. Например, `140` увеличивает слой на 40% относительно обычного размера.

Изображения и настройки сохраняются автоматически. Если при следующем запуске выбранного файла нет, этот слой подхватывает демо. Когда файл снова появится по исходному пути, следующий запуск восстановит его.

Для автоматического удаления фона у непрозрачных картинок установи дополнительный пакет в то же окружение Python.

```powershell
python -m pip install "rembg[cpu]"
```

При первой вырезке скачивается модель `isnet-general-use`. Дальше она обрабатывает изображения локально. Если модель недоступна, приложение оформляет объект на бумажной карточке. Тот же вариант можно выбрать через «Сохранить фон персонажа».

## Импорт в Resolve

1. В верхней части окна выбери частоту таймлайна, **30 fps** или **60 fps**. Темп анимации и длительность коллажа совпадают для обеих частот. Нажми «Экспорт .comp» и выбери папку для материалов. Каждый экспорт создаёт собственную папку с `collage.comp` и `media`.
2. На странице **Edit** добавь пустой клип **Fusion Composition** на таймлайн с выбранной частотой. Задай ему длительность, которую показывает приложение.
3. Открой этот клип на странице **Fusion** и выбери **File → Import Fusion Composition**. Укажи экспортированный `collage.comp`.
4. Вернись на страницу **Edit**, чтобы воспроизвести или передвинуть клип. Если в Fusion медиа показались как Offline, попробуй экспорт с включённым «EXR для совместимости».

Храни экспортированную папку на месте, пока композиция используется на таймлайне. Ноды `Loader` ссылаются на подготовленные файлы по абсолютным путям.

## Добавление эффекта

Создай модуль в `effects/` по примеру `effects/photo_stack.py`. Укажи постоянный идентификатор, подписи на двух языках, источники, параметры и функции подготовки слоёв, превью и построения графа Fusion. Зарегистрируй `Effect` в `effects/__init__.py` и положи стартовые изображения в `demo/<идентификатор>/`. Имена файлов задаются в описании источников эффекта.

## Изображения примера

Четыре изображения в `demo/photo_stack/` созданы встроенным ImageGen.

<details>
<summary>Запросы для генерации</summary>

- `paper.png` — Generate the full-bleed background asset for a handmade photographic paper collage, wide landscape 16:9. A flat sheet of matte warm ivory recycled drawing paper, subtle fine visible fibers and little warmer specks, professionally scanned from directly overhead, soft even exposure. Premium printed editorial scrapbook feel. Entire image is just the paper surface, subtle enough for photos to sit on top. No sheet edges, no props, no vignette, no text.
- `left.png` — Create one standalone 4:3 landscape sample photograph for an editorial paper collage about the Italian coast. Analog travel photography, summer Mediterranean coastal village seen from below with pale stone and an ochre facade, saturated blue water and muted rich teal sky, soft film texture, postcard-worthy. Fill the image edge to edge with the image itself. Keep the main subject in the central two thirds. No text, no lettering, no frame, no border, no collage effects.
- `right.png` — Create one standalone 4:3 landscape sample photograph for an editorial paper collage. Close mid-distance Italian Mediterranean summer beach scene with terracotta striped parasols, soft sandy warm tones, and a glimpse of deep teal water. Analog travel photograph with subtle film texture, editorial postcard style. Strong warm contrast to a separate cool nautical photo. Main shapes in the central two thirds. No text, no frame, no border, no collage effects.
- `character.png` — Create one isolated object illustration for a handmade Italian seaside paper collage. A charming illustrated ivory and gray seagull with vivid orange beak and red-orange thin legs, slightly cocked head, turned three quarters left, complete body from crest to toes. Vintage hand-painted gouache with fine print grain and simple expressive shapes, very readable at small scale. Use a genuinely transparent background. No border, no shadows, no lettering, no scene, no extra objects. Center the complete bird with reasonable margin.

</details>
