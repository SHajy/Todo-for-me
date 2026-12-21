@echo off
rem Picks the message language (tr / en / ru) from Windows UI language. Override: set TODO_LANG=ru
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
if not defined TODO_LANG for /f "delims=" %%i in ('powershell -NoProfile -Command "(Get-UICulture).TwoLetterISOLanguageName" 2^>nul') do set "TODO_LANG=%%i"
if /i not "%TODO_LANG%"=="tr" if /i not "%TODO_LANG%"=="ru" set "TODO_LANG=en"
call :m_%TODO_LANG%
exit /b 0

:m_tr
set "M_NOPY=Python 3.12 veya üstü bulunamadı. https://www.python.org/downloads/ adresinden kurun ve 'Add python.exe to PATH' kutusunu işaretleyin."
set "M_VENV=Sanal ortam oluşturuluyor..."
set "M_PIP=Paketler kuruluyor..."
set "M_ONLINE=Paketler pakette bulunamadi, internetten indiriliyor..."
set "M_DB=Veritabanı hazırlanıyor..."
set "M_STATIC=Statik dosyalar toplanıyor..."
set "M_OWNER=Tek kullanıcılı hesabı oluşturun:"
set "M_OWNER_EXISTS=Hesap zaten var, atlanıyor."
set "M_DONE=Kurulum tamamlandı. Başlatmak için baslat.bat dosyasına çift tıklayın."
set "M_NOSETUP=Önce kur.bat dosyasını çalıştırın."
set "M_STARTING=Todo başlatılıyor..."
set "M_STOPPED=Todo durduruldu."
set "M_NOTRUNNING=Çalışan bir Todo bulunamadı."
set "M_UPDATING=Güncelleniyor..."
set "M_UPDATED=Güncelleme tamamlandı."
set "M_NOGIT=Git bulunamadı; kod güncellenmedi, yalnızca paketler ve veritabanı güncellendi."
set "M_SHORTCUT=Masaüstü kısayolu oluşturuldu: Todo"
exit /b 0

:m_en
set "M_NOPY=Python 3.12 or newer was not found. Install it from https://www.python.org/downloads/ and tick 'Add python.exe to PATH'."
set "M_VENV=Creating virtual environment..."
set "M_PIP=Installing packages..."
set "M_ONLINE=Bundled packages did not fit, downloading from the internet..."
set "M_DB=Preparing database..."
set "M_STATIC=Collecting static files..."
set "M_OWNER=Create the single-user account:"
set "M_OWNER_EXISTS=Account already exists, skipping."
set "M_DONE=Setup complete. Double-click baslat.bat to start."
set "M_NOSETUP=Run kur.bat first."
set "M_STARTING=Starting Todo..."
set "M_STOPPED=Todo stopped."
set "M_NOTRUNNING=No running Todo found."
set "M_UPDATING=Updating..."
set "M_UPDATED=Update complete."
set "M_NOGIT=Git not found; code was not updated, only packages and database."
set "M_SHORTCUT=Desktop shortcut created: Todo"
exit /b 0

:m_ru
set "M_NOPY=Python 3.12 или новее не найден. Установите его с https://www.python.org/downloads/ и отметьте «Add python.exe to PATH»."
set "M_VENV=Создаётся виртуальное окружение..."
set "M_PIP=Устанавливаются пакеты..."
set "M_ONLINE=Пакеты из комплекта не подошли, загрузка из интернета..."
set "M_DB=Подготавливается база данных..."
set "M_STATIC=Собираются статические файлы..."
set "M_OWNER=Создайте учётную запись единственного пользователя:"
set "M_OWNER_EXISTS=Учётная запись уже существует, пропускаем."
set "M_DONE=Установка завершена. Для запуска дважды щёлкните baslat.bat."
set "M_NOSETUP=Сначала запустите kur.bat."
set "M_STARTING=Todo запускается..."
set "M_STOPPED=Todo остановлен."
set "M_NOTRUNNING=Запущенный Todo не найден."
set "M_UPDATING=Обновление..."
set "M_UPDATED=Обновление завершено."
set "M_NOGIT=Git не найден; код не обновлён, обновлены только пакеты и база данных."
set "M_SHORTCUT=Ярлык на рабочем столе создан: Todo"
exit /b 0
