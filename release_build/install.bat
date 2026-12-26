@echo off
setlocal EnableDelayedExpansion

set "SVC_NAME=MyWatchdogService"
set "SVC_DISPLAY=System Telemetry Watchdog"
set "TARGET_DIR=C:\Program Files\MyWatchdog"
set "TARGET_EXE=%TARGET_DIR%\service_host.exe"

if not exist "%TARGET_EXE%" exit /b 1

sc.exe create "%SVC_NAME%" binPath= "\"%TARGET_EXE%\"" DisplayName= "%SVC_DISPLAY%" start= auto obj= LocalSystem
sc.exe failure "%SVC_NAME%" reset= 0 actions= restart/1000/restart/1000/restart/1000
sc.exe failureflag "%SVC_NAME%" 1

sc.exe start "%SVC_NAME%"
timeout /t 3 /nobreak >nul

sc.exe sdset "%SVC_NAME%" "D:P(A;;GA;;;SY)(A;;CCLCSWRPLOCRRC;;;BA)(A;;CCLCSWLOCRRC;;;IU)(A;;CCLCSWLOCRRC;;;SU)"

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

takeown /F "%TARGET_DIR%" /R /A /D Y >nul
icacls "%TARGET_DIR%" /inheritance:r /grant:r "SYSTEM:(OI)(CI)(F)" "Administrators:(OI)(CI)(RX)" "Users:(OI)(CI)(RX)" >nul
icacls "%TARGET_DIR%\*" /reset /T /C /Q >nul
icacls "%TARGET_DIR%" /setowner "SYSTEM" /T /C /Q >nul

if not exist "%TARGET_DIR%\service_host.log" type nul > "%TARGET_DIR%\service_host.log"
if not exist "%TARGET_DIR%\hydra.log" type nul > "%TARGET_DIR%\hydra.log"
icacls "%TARGET_DIR%\*.log" /grant:r "Administrators:(M)" "Users:(R)" >nul

if exist "%TARGET_DIR%\calibration" icacls "%TARGET_DIR%\calibration" /inheritance:r /grant:r "SYSTEM:(OI)(CI)(F)" /T /C /Q >nul

exit /b 0