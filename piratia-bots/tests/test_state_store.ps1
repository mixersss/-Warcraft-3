# Runs in Windows PowerShell 5.1 or PowerShell 7; does not access SQL or DPAPI.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path $PSScriptRoot -Parent) 'src/state_store.ps1')

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}

$root = Join-Path ([IO.Path]::GetTempPath()) ('piratia-state-test-' + [Guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($root)
try {
    # Reproduce the old failure, including PowerShell's null->empty conversion.
    $old = Join-Path $root 'old.json'
    $tmp = Join-Path $root 'old.tmp'
    [IO.File]::WriteAllText($old, 'previous')
    [IO.File]::WriteAllText($tmp, 'replacement')
    $caught = $false
    try { [IO.File]::Replace($tmp, $old, $null) } catch {
        $failure = $_.Exception
        while ($null -ne $failure.InnerException) { $failure = $failure.InnerException }
        $caught = $failure -is [ArgumentException]
    }
    Assert-True $caught 'The original ArgumentException was not reproduced.'
    Assert-True ([IO.File]::ReadAllText($old) -eq 'previous') 'Original state changed on failed replace.'

    $path = Join-Path $root 'bot-local.json'
    $state = [PSCustomObject]@{version=1;windows_sid='test';bots=@()}
    for ($index=1; $index -le 3; $index++) {
        $state.bots += [PSCustomObject]@{account="test$index";password_dpapi="encrypted-placeholder-$index"}
        Save-BotState -State $state -Path $path
        $loaded = [IO.File]::ReadAllText($path) | ConvertFrom-Json
        Assert-True (@($loaded.bots).Count -eq $index) 'Not all appended bot records were saved.'
        Assert-True ($loaded.bots[0].account -eq 'test1') 'Previously saved identity was changed.'
        Assert-True (-not [IO.File]::Exists("$path.tmp")) 'Temporary file was not consumed.'
    }
    $backups = @([IO.Directory]::GetFiles($root, 'bot-local.json.backup-*'))
    Assert-True ($backups.Count -eq 2) 'Expected two preserved backups.'
    $counts = @($backups | ForEach-Object { @(([IO.File]::ReadAllText($_) | ConvertFrom-Json).bots).Count })
    Assert-True ($counts -contains 1 -and $counts -contains 2) 'Backup contents are not the previous states.'
    # Restart with an existing cache plus a stale temp from the failed Alpha 02 run.
    [IO.File]::WriteAllText("$path.tmp", 'incomplete older attempt')
    $resumed = [IO.File]::ReadAllText($path) | ConvertFrom-Json
    $resumed.bots = @($resumed.bots)
    Save-BotState -State $resumed -Path $path
    $final = [IO.File]::ReadAllText($path) | ConvertFrom-Json
    Assert-True (@($final.bots).Count -eq 3) 'Restart lost bot identities.'
    Assert-True ($final.bots[0].password_dpapi -eq 'encrypted-placeholder-1') 'Restart changed a saved credential.'
    # Upgrade an old three-bot cache without touching login data or an existing PIN.
    Add-Member -InputObject $final.bots[1] -NotePropertyName 'secondary_password_dpapi' -NotePropertyValue 'keep-existing-secondary'
    $changed = Initialize-BotSecondaryPasswordState -State $final -Count 3 -CreateProtectedPassword { 'protected-secondary-placeholder' }
    Assert-True $changed 'Old cache did not receive missing secondary-password fields.'
    Assert-True ($final.bots[1].secondary_password_dpapi -eq 'keep-existing-secondary') 'Existing secondary password was replaced.'
    Assert-True ($final.bots[0].password_dpapi -eq 'encrypted-placeholder-1') 'Cache migration changed a login credential.'
    Save-BotState -State $final -Path $path
    $migrated = [IO.File]::ReadAllText($path) | ConvertFrom-Json
    $changed = Initialize-BotSecondaryPasswordState -State $migrated -Count 3 -CreateProtectedPassword { throw 'Repeated migration must not generate credentials.' }
    Assert-True (-not $changed) 'Repeated migration changed saved PINs.'
    Assert-True ($migrated.bots[2].secondary_password_dpapi -eq 'protected-secondary-placeholder') 'Migrated encrypted field was lost.'
    # Alpha41 accepts300; preserve every existing encrypted credential.
    # Mix legacy missing PIN fields with already-provisioned records; never reroll.
    foreach ($populationCount in @(1, 10, 30, 60, 100, 200, 300, 400, 600)) {
        $population = [PSCustomObject]@{version=1;windows_sid='test';bots=@()}
        for ($index=1; $index -le $populationCount; $index++) {
            $entry = [PSCustomObject]@{account="test$index";password_dpapi="keep-login-$index"}
            if ($index % 2 -eq 0) {
                Add-Member -InputObject $entry -NotePropertyName 'secondary_password_dpapi' -NotePropertyValue "keep-pin-$index"
            }
            $population.bots += $entry
        }
        $changed = Initialize-BotSecondaryPasswordState -State $population -Count $populationCount -CreateProtectedPassword { 'new-pin-placeholder' }
        Assert-True $changed "Missing PINs were not migrated for count $populationCount."
        Save-BotState -State $population -Path $path
        $reloaded = [IO.File]::ReadAllText($path) | ConvertFrom-Json
        Assert-True (@($reloaded.bots).Count -eq $populationCount) 'Population size changed on save.'
        for ($index=1; $index -le $populationCount; $index++) {
            $entry = @($reloaded.bots)[$index-1]
            Assert-True ($entry.password_dpapi -eq "keep-login-$index") 'Login credential was changed.'
            $expected = if ($index % 2 -eq 0) { "keep-pin-$index" } else { 'new-pin-placeholder' }
            Assert-True ($entry.secondary_password_dpapi -eq $expected) 'PIN was lost or overwritten.'
        }
        $changed = Initialize-BotSecondaryPasswordState -State $reloaded -Count $populationCount -CreateProtectedPassword { throw 'Existing population must not generate credentials.' }
        Assert-True (-not $changed) 'Population migration was not idempotent.'
    }
    foreach ($invalidCount in @(0,601)) {
        $rejected = $false
        try {
            Initialize-BotSecondaryPasswordState -State $population -Count $invalidCount -CreateProtectedPassword { throw 'Invalid count reached generator.' }
        } catch { $rejected = $_.FullyQualifiedErrorId -like 'ParameterArgumentValidationError*' }
        Assert-True $rejected 'Unsupported population count was accepted.'
    }
    foreach ($ordinal in @(1, 78, 200, 203)) {
        $rejected = $false
        try { Assert-BotAccountMayBeCreated -Ordinal $ordinal -ExistingCount 200 -ConfirmedIndices @(203) }
        catch { $rejected = $true }
        Assert-True $rejected 'A saved or confirmed account was allowed to be recreated.'
    }
    foreach ($ordinal in @(201, 202, 300)) {
        Assert-BotAccountMayBeCreated -Ordinal $ordinal -ExistingCount 200 -ConfirmedIndices @(203)
    }
    $oldGrowth = [PSCustomObject]@{version=1;base_count=200;target_count=300;confirmed_indices=@(203)}
    $newGrowth = [PSCustomObject]@{version=1;base_count=300;target_count=400;confirmed_indices=@(301,399)}
    [IO.File]::WriteAllText((Join-Path $root 'population-growth.json'), ($oldGrowth | ConvertTo-Json))
    [IO.File]::WriteAllText((Join-Path $root 'population-growth-400.json'), ($newGrowth | ConvertTo-Json))
    $protected = @(Get-BotGrowthConfirmedIndices -DataPath $root)
    Assert-True ($protected.Count -eq 3 -and 203 -in $protected -and 301 -in $protected -and 399 -in $protected) 'Both expansion confirmations must be retained.'
    $rejected = $false
    try { Assert-BotAccountMayBeCreated -Ordinal 399 -ExistingCount 300 -ConfirmedIndices $protected }
    catch { $rejected = $true }
    Assert-True $rejected 'Confirmed new account was allowed to be replaced.'
    Assert-BotAccountMayBeCreated -Ordinal 400 -ExistingCount 300 -ConfirmedIndices $protected
    $sixHundred = [PSCustomObject]@{version=1;base_count=400;target_count=600;confirmed_indices=@(401,599)}
    $sixPath = Join-Path $root 'population-growth-600.json'
    [IO.File]::WriteAllText($sixPath, ($sixHundred | ConvertTo-Json))
    $protected = @(Get-BotGrowthConfirmedIndices -DataPath $root)
    Assert-True ($protected.Count -eq 5 -and 401 -in $protected -and 599 -in $protected) '600 confirmations were lost.'
    foreach ($ordinal in @(1,400,401,599)) {
        $rejected = $false
        try { Assert-BotAccountMayBeCreated -Ordinal $ordinal -ExistingCount 400 -ConfirmedIndices $protected }
        catch { $rejected = $true }
        Assert-True $rejected 'An old400 or confirmed new account could be recreated.'
    }
    Assert-BotAccountMayBeCreated -Ordinal 600 -ExistingCount 400 -ConfirmedIndices $protected
    $sixHundred.base_count = 500
    [IO.File]::WriteAllText($sixPath, ($sixHundred | ConvertTo-Json))
    $rejected = $false
    try { Get-BotGrowthConfirmedIndices -DataPath $root }
    catch { $rejected = $true }
    Assert-True $rejected 'Wrong 600 base count was accepted.'
    $sixHundred.base_count = 400
    [IO.File]::WriteAllText($sixPath, ($sixHundred | ConvertTo-Json))
    $newGrowth.confirmed_indices = @(201)
    [IO.File]::WriteAllText((Join-Path $root 'population-growth-400.json'), ($newGrowth | ConvertTo-Json))
    $rejected = $false
    try { Get-BotGrowthConfirmedIndices -DataPath $root }
    catch { $rejected = $true }
    Assert-True $rejected 'Out of range expansion confirmation was accepted.'
    [Console]::Out.WriteLine('PASS: saves, backups, restart and PIN migration preserve credentials; populations through600 accepted, 0/601 rejected; old400 and native-confirmed new accounts protected.')
} finally {
    [IO.Directory]::Delete($root, $true)
}
