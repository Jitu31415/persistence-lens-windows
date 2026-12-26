@echo off
setlocal EnableDelayedExpansion

:: ============================================================================
:: 1. CONFIGURATION VARIABLES
:: ============================================================================
set "SVC_NAME=MyWatchdogService"
set "SVC_DISPLAY=System Telemetry Watchdog"
set "SOURCE_DIR=%~dp0guardian.dist"
set "TARGET_DIR=C:\Program Files\MyWatchdog"
set "TARGET_EXE=%TARGET_DIR%\service_host.exe"
set "BACKUP_SDDL=%~dp0sddl_backup.txt"

:: ============================================================================
:: 2. VERIFY ADMINISTRATOR PRIVILEGES & SOURCE PAYLOAD
:: ============================================================================
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [ERROR] Administrator privileges required. Right-click and Run as Administrator.
    pause
    exit /b 1
)

if not exist "%SOURCE_DIR%\service_host.exe" (
    echo [ERROR] service_host.exe not found in: "%SOURCE_DIR%"
    pause
    exit /b 1
)

if not exist "%SOURCE_DIR%\guardian.exe" (
    echo [ERROR] guardian.exe not found in: "%SOURCE_DIR%"
    pause
    exit /b 1
)

:: ============================================================================
:: 3. STAGE DIRECTORY AND COPY FULL STANDALONE PAYLOAD
:: ============================================================================
echo [1/7] Staging directory and copying payload...
if not exist "%TARGET_DIR%" mkdir "%TARGET_DIR%"
robocopy "%SOURCE_DIR%" "%TARGET_DIR%" /E /IS /IT /NFL /NDL /NJH /NJS >nul
if %errorLevel% GEQ 8 (
    echo [ERROR] Robocopy failed with code %errorLevel%.
    pause
    exit /b 1
)

:: ============================================================================
:: 4. REGISTER SERVICE AND CONFIGURE AUTO-RESURRECTION
:: ============================================================================
echo [2/7] Registering service [%SVC_NAME%] with SCM...
sc.exe create "%SVC_NAME%" binPath= "\"%TARGET_EXE%\"" DisplayName= "%SVC_DISPLAY%" start= auto obj= LocalSystem

echo [3/7] Configuring 1-second kernel crash recovery...
sc.exe failure "%SVC_NAME%" reset= 0 actions= restart/1000/restart/1000/restart/1000
sc.exe failureflag "%SVC_NAME%" 1

:: ============================================================================
:: 5. START SERVICE BEFORE APPLYING LOCKS
:: ============================================================================
echo [4/7] Starting service...
sc.exe start "%SVC_NAME%"
timeout /t 3 /nobreak >nul

goto :eof

:: ============================================================================
:: 6. LOCK SERVICE SDDL (RESTRICT ADMIN TO READ/START ONLY, SYSTEM FULL CONTROL)
:: ============================================================================
echo [5/7] Backing up SDDL and locking Service DACL against Administrators...
sc.exe sdshow "%SVC_NAME%" > "%BACKUP_SDDL%"
sc.exe sdset "%SVC_NAME%" "D:P(A;;GA;;;SY)(A;;CCLCSWRPLOCRRC;;;BA)(A;;CCLCSWLOCRRC;;;IU)(A;;CCLCSWLOCRRC;;;SU)"

:: ============================================================================
:: 7. LOCK SERVICE REGISTRY KEY AGAINST ADMINISTRATOR TAMPERING
:: ============================================================================
echo [6/7] Locking HKLM\SYSTEM\CurrentControlSet\Services\%SVC_NAME% Registry ACL...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$regPath = 'HKLM:\SYSTEM\CurrentControlSet\Services\%SVC_NAME%'; " ^
    "$acl = Get-Acl $regPath; " ^
    "$acl.SetAccessRuleProtection($true, $false); " ^
    "$sysSid = New-Object System.Security.Principal.SecurityIdentifier('S-1-5-18'); " ^
    "$admSid = New-Object System.Security.Principal.SecurityIdentifier('S-1-5-32-544'); " ^
    "$usrSid = New-Object System.Security.Principal.SecurityIdentifier('S-1-5-32-545'); " ^
    "$acl.AddAccessRule((New-Object System.Security.AccessControl.RegistryAccessRule($sysSid, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow'))); " ^
    "$acl.AddAccessRule((New-Object System.Security.AccessControl.RegistryAccessRule($admSid, 'ReadKey', 'ContainerInherit,ObjectInherit', 'None', 'Allow'))); " ^
    "$acl.AddAccessRule((New-Object System.Security.AccessControl.RegistryAccessRule($usrSid, 'ReadKey', 'ContainerInherit,ObjectInherit', 'None', 'Allow'))); " ^
    "Set-Acl -Path $regPath -AclObject $acl"

:: ============================================================================
:: 8. LOCK NTFS FOLDER AND FILE PERMISSIONS WITH ICACLS
:: ============================================================================
echo [7/7] Locking NTFS permissions on "%TARGET_DIR%"...
takeown /F "%TARGET_DIR%" /R /A /D Y >nul
icacls "%TARGET_DIR%" /inheritance:r /grant:r "SYSTEM:(OI)(CI)(F)" "Administrators:(OI)(CI)(RX,WDAC,WO)" "Users:(OI)(CI)(RX)" >nul
icacls "%TARGET_DIR%\*" /reset /T /C /Q >nul
icacls "%TARGET_DIR%" /setowner "SYSTEM" /T /C /Q >nul
icacls "%TARGET_DIR%" /grant:r "Administrators:(OI)(CI)(RX)" /deny "Administrators:(OI)(CI)(DE,DC,W,WA,WDAC,WO)" "Users:(OI)(CI)(DE,DC,W,WA,WDAC,WO)" >nul

echo.
echo [SUCCESS] Service, Registry Key, and NTFS Directory are now locked against Admin tampering.
pause