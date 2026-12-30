# Reads the words in a picture with the text recognition that is part of Windows. It stays open: a line in is the path of a picture,
# a line out is what stands in it, as JSON: [[text, left, top, right, bottom], ...]. Nothing leaves the PC. It ends when nobody writes any more.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Foundation, ContentType = WindowsRuntime]
$as = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-For($op, $type) { $t = $as.MakeGenericMethod($type).Invoke($null, @($op)); $null = $t.Wait(); $t.Result }
$out = New-Object System.IO.StreamWriter ([Console]::OpenStandardOutput()), (New-Object System.Text.UTF8Encoding $false); $out.AutoFlush = $true
$in = New-Object System.IO.StreamReader ([Console]::OpenStandardInput()), (New-Object System.Text.UTF8Encoding $false)
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage((New-Object Windows.Globalization.Language 'en-US'))
if (!$engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (!$engine) { $out.WriteLine('"none"'); exit }
$out.WriteLine('"ready"')
while ($null -ne ($path = $in.ReadLine())) {
    try {
        # out of the memory, not out of the file: Windows keeps an opened file locked for a while, and the next picture could not be written
        $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream((New-Object System.IO.MemoryStream (, [System.IO.File]::ReadAllBytes($path))))
        $decoder = Wait-For ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bitmap = Wait-For ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $said = Wait-For ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult]); $bitmap.Dispose(); $stream.Dispose(); $rows = @()
        foreach ($l in $said.Lines) {
            $r = @($l.Words | ForEach-Object { $_.BoundingRect })
            $rows += , @($l.Text, [int]($r | ForEach-Object { $_.Left } | Measure-Object -Minimum).Minimum, [int]($r | ForEach-Object { $_.Top } | Measure-Object -Minimum).Minimum, [int]($r | ForEach-Object { $_.Right } | Measure-Object -Maximum).Maximum, [int]($r | ForEach-Object { $_.Bottom } | Measure-Object -Maximum).Maximum)
        }
        $out.WriteLine((ConvertTo-Json -InputObject @($rows) -Compress -Depth 4))
    } catch { $out.WriteLine('[]') }
}
