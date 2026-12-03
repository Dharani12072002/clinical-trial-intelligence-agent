param([string]$Docx, [string]$Pdf)
# Open the report in Word, update the TOC / figure and table lists and all fields, save, export PDF.
$ErrorActionPreference = "Stop"
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open((Resolve-Path $Docx).Path, $false, $false, $false)
    for ($pass = 1; $pass -le 2; $pass++) {
        foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
        $null = $doc.Fields.Update()
        $doc.Repaginate()
    }
    "TOCs: $($doc.TablesOfContents.Count) | pages: $($doc.ComputeStatistics(2)) | words: $($doc.ComputeStatistics(0))"
    $doc.Save()
    $doc.ExportAsFixedFormat($Pdf, 17)
    $doc.Close()
    "exported $Pdf"
} finally {
    $word.Quit()
}
