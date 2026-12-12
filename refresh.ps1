param([Parameter(Mandatory)][string]$Source,[Parameter(Mandatory)][string]$Project,
[string]$Tile='', [switch]$Fine,[switch]$NoContours,[switch]$NoVegetation,
[string]$MapFile='', [string]$Attribution='', [string]$Options='',
[ValidateRange(2,16)][int]$MemoryGiB=6,[ValidateRange(1,6)][int]$CPUs=4,
[ValidateRange(0,100000)][int]$Stride=0)
$ErrorActionPreference='Stop'
$Source=(Resolve-Path -LiteralPath $Source).Path.TrimEnd('\')
$Project=(Resolve-Path -LiteralPath $Project).Path.TrimEnd('\')
if (($Project+'\').StartsWith($Source+'\','OrdinalIgnoreCase') -or ($Source+'\').StartsWith($Project+'\','OrdinalIgnoreCase')) {throw 'Overlapping paths'}
foreach ($path in @($Source,$Project)) {
    $dir=$path
    while($dir) {
        if ((Get-Item -LiteralPath $dir).Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'Linked path'}
        $dir=Split-Path -Parent $dir
    }
}
if ($Options -match '[^a-z0-9 .-]' -or $Options -match '--(tile|stride|map|attribution|contours|vegetation)') {throw 'Invalid options'}
if ($Tile -and $Tile -notmatch '^tiles/-?[0-9]+_-?[0-9]+$') {throw 'Bad tile'}
$lock=[IO.File]::Open("$Project.lock",'OpenOrCreate','ReadWrite','None')
try {
    # Optional owner-managed profile. Explicit CLI values take precedence.
    $config=Join-Path $Project 'reference-settings.json'
    if(Test-Path -LiteralPath $config) {
        $profileData=Get-Content -Raw -Encoding UTF8 -LiteralPath $config | ConvertFrom-Json
        foreach($key in 'Stride','Options','CPUs','MemoryGiB','MapFile','Attribution','Fine','NoVegetation','NoContours'){
            if (!$PSBoundParameters.ContainsKey($key) -and $null -ne $profileData.$key) {
                Set-Variable -Name $key -Value $profileData.$key
            }
        }
        if ($Options -match '[^a-z0-9 .-]' -or $Stride -lt 0 -or $MemoryGiB -lt 2 -or $MemoryGiB -gt 16 -or $CPUs -lt 1 -or $CPUs -gt 6) {throw 'Invalid profile bounds'}
    }
    if(!$PSBoundParameters.ContainsKey('Fine') -and (Test-Path -LiteralPath "$Project\reference.json")){
        if((Get-Content -Raw -LiteralPath "$Project\reference.json"|ConvertFrom-Json).parameters.fine){$Fine=$true}
    }
    $manifest=Get-Content -LiteralPath "$Project\manifest.json" -Raw | ConvertFrom-Json
    $settings=(Get-Content -LiteralPath "$Project\project.json" -Raw | ConvertFrom-Json).settings
    $tiles=@($manifest.layers | Where-Object {$_.type -eq 'terrain' -and (!$Tile -or $_.tile -eq $Tile)})
    if (!$tiles.Count) {throw 'Unknown tile'}
    $points=($settings.inputs | Where-Object kind -eq points | Measure-Object count -Sum).Sum
    $nodes=[math]::Pow(($settings.tile/$settings.step+1),2)
    $estimate=[int64]($tiles.Count*(20*[math]::Pow(($settings.pixels+2),2)+$nodes*$(if($Fine){1800}else{480})) + 56*$points/[math]::Max(1,$Stride))
    $free=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($Project)).AvailableFreeSpace
    Write-Output "Free $free bytes, estimated new assets $estimate bytes, temporary reserve 512 MiB"
    if ($free -lt $estimate+512MB) {throw 'Insufficient free disk space'}
    $common=@('run','--rm','--network','none','--pull','never','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--memory',"${MemoryGiB}g",'--cpus',"$CPUs",'-e',"HOST_FREE=$free",'-v',"${Project}:/project:rw")
    $flags=@($Options.Split(' ') | Where-Object {$_})
    # argparse's --derive consumes only known derivative names. Reject abbreviated flags.
    foreach($arg in $flags){
        if($arg.StartsWith('--') -and $arg -notin @('--derive','--mode','--strength','--blend','--az','--alt','--multi','--range','--scale','--opacity','--color')){throw 'Unknown parameter'}
    }
    $subset=@()
    if($Tile){$subset=@('--tile',$Tile)}
    if($MapFile){
        $map=Get-Item -LiteralPath $MapFile
        if (!$Attribution -or $map.PSIsContainer -or $map.FullName.StartsWith($Project+'\','OrdinalIgnoreCase')) {throw 'Provide external map and attribution'}
        $common+=@('-v',"$($map.FullName):/maps/map.tif:ro")
        $flags+=@('--map','map.tif','--attribution',$Attribution)
    }
    if(!$NoVegetation){$flags+='--vegetation'}
    if(!$NoContours){
        $interval=@()
        if($Fine){$interval+='--fine'}
        podman @common localhost/sbnorth/contours:0.2.1.1 @subset @interval
        if($LASTEXITCODE){throw 'Contours failed'}
        $flags+='--contours'
    }
    $id=podman image inspect --format '{{.Id}}' localhost/sbnorth/reference:0.2.1.1
    if($LASTEXITCODE){throw 'Build image first'}
    podman @common -e "IMAGE_ID=$id" -v "${Source}:/input:ro" $id @subset --stride $Stride @flags
    if($LASTEXITCODE){throw 'Reference processing failed'}
    Get-ChildItem -LiteralPath $Project -File -Recurse | Measure-Object Length -Sum | Select-Object Count,Sum
    Write-Output "Final free bytes $([IO.DriveInfo]::new([IO.Path]::GetPathRoot($Project)).AvailableFreeSpace)"
} finally {$lock.Dispose()}