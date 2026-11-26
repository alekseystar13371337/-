# Проверка интерфейса Спорт-Админ.РФ

## Дизайн и анимации

Главная адресована руководителям клубов, секций и спортивных школ. Тёмная палитра с лаймовым акцентом и кадр тренировки опираются на спортивный пресет VANGUARD из Motion Web Design. Порядок блоков ведёт от возможностей платформы к подключению. В кабинете основное внимание отведено навигации, результатам действий и читаемости таблиц.

Таймлайн GSAP показывает заголовок, действия и карточку расписания по очереди. ScrollTrigger запускает появление групп блоков. Анимации переключения раздела и графиков занимают меньше полусекунды. React-хуки очищают анимации при смене страницы. При включённом уменьшении движения содержимое сразу показывается в окончательном состоянии.

В кабинете появились поиск разделов через Ctrl+K, мобильное меню, быстрые переходы с обзора, поиск по записям и фильтры журнала и реестра документов. Русское название «Спорт-Админ.РФ» используется в интерфейсе, заголовках вкладок и подписи просмотра в Метрике.

## Результаты проверки

| Проверка | Результат |
| --- | --- |
| Сборка Next.js и аудит npm | Успешно. По результатам npm audit у зависимостей не обнаружено известных уязвимостей. |
| Автоматические проверки Django | 6 из 6. |
| Проверки Brief2Motion в Chrome 158 | 28 из 28. Для приложения Next.js проверка запрашивает корневой маршрут. |
| Размеры окна | На 1440, 390 и 320 пикселях главная без горизонтальной прокрутки. |
| Производительность главной | В тестовом запуске p95 времени кадра 6,2 мс на ПК и в эмуляции телефона. Объём загрузки 0,23 и 0,25 МиБ соответственно. |
| Доступность главной | Видимый фокус на 12 элементах. Проверены контраст текста, уменьшение движения, читаемость при отключённых JavaScript и WebGL. |
| Сквозные сценарии | Отправка заявки, вход, поиск раздела и спортсмена, сохранение посещаемости, загрузка и скачивание PDF, разрешения на файл, отчёты DEMO и проверка статуса интеграции. |
| Навигация на телефоне | Меню тренера ведёт к доступным разделам. Меню администратора закрывается после изменения ширины окна. |

Скриншоты размещены в каталоге «Материалы/Скриншоты». Мобильные версии главной и меню показаны на снимках 08 и 09. Проверки API Яндекса в этой итерации выполнены в DEMO. Замеры относятся к локальной сборке и конфигурации тестового Chrome.

## Проверка регистрации и выбора клуба

В браузере проверены отдельные переходы с главной, поиск клуба по городу, два шага регистрации, ожидание подтверждения, подключение к двум клубам и переключение расписаний. Оба шага формы проверены на ширинах 320 и 390 пикселей. Страница регистрации прошла 28 из 28 проверок Brief2Motion. Сервер прошёл 14 тестов Django, включая разграничение доступа между клубами и подключение второго клуба по приглашению.

## Источники

GSAP 3.15.1 и @gsap/react 2.1.2 зафиксированы в файле зависимостей сайта. Применены инструкции [GSAP Skills](https://github.com/greensock/gsap-skills), [Brief2Motion](https://github.com/qualixar/brief2motion) и [Motion Web Design](https://github.com/motionharvest/agent-skills/tree/main/motion-web-design).

Иллюстрация тренировки создана встроенным ImageGen и сохранена в `frontend/public/media/club-training.webp`. Запрос для генерации приведён ниже.

> Photorealistic editorial sports photograph for the right side of a professional Russian sports club administration software website. Landscape 4:3 crop. In a modern indoor cheerleading and acrobatics training studio, a small adult women's cheerleading team of three in coordinated simple deep navy training apparel with subtle lime details, central adult athlete performing a clean energetic side extension or cheer jump captured in a credible pose on a dark blue gym mat, two adult teammates behind in light motion blur facing toward center. Deep ink navy and blue-gray studio, side-lit natural dramatic daylight from tall industrial windows, slight film grain, authentic editorial photo with natural skin and realistic anatomy, polished sports brand mood. Center-right subject with some lower bottom room for a small UI overlay. No text, no logos, no brand insignia, no graphics, no watermarks. A single cohesive sports photograph.
