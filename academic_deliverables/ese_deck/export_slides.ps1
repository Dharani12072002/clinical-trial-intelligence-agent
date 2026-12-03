param([string]$Deck, [string]$OutDir, [int]$Width = 1600)
# Export every slide of $Deck to PNG files in $OutDir using PowerPoint.
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force $OutDir | Out-Null
Get-ChildItem $OutDir -Filter "slide-*.png" | Remove-Item -Force
$pp = New-Object -ComObject PowerPoint.Application
try {
    $pres = $pp.Presentations.Open((Resolve-Path $Deck).Path, $true, $false, $false)
    $ratio = $pres.PageSetup.SlideHeight / $pres.PageSetup.SlideWidth
    $h = [int]($Width * $ratio)
    foreach ($s in $pres.Slides) {
        $name = "slide-{0:D2}.png" -f $s.SlideIndex
        $s.Export((Join-Path $OutDir $name), "PNG", $Width, $h)
    }
    "exported $($pres.Slides.Count) slides to $OutDir"
    $pres.Close()
} finally {
    $pp.Quit()
}
