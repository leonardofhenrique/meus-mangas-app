param([string]$Lista)
# OCR do Windows (Windows.Media.Ocr, ja vem no Windows 10/11): le cada imagem da lista
# (caminhos separados por '|') e escreve, uma linha JSON por imagem, as palavras com a posicao.
# Usado por sumario.py para ler o sumario dos volumes .cbz.
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Esperar($op, [Type]$tipo) { $t = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
$motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
foreach ($img in ($Lista -split '\|')) {
  try {
    $arq = Esperar ([Windows.Storage.StorageFile]::GetFileFromPathAsync($img)) ([Windows.Storage.StorageFile])
    $fluxo = Esperar ($arq.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $dec = Esperar ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($fluxo)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp = Esperar ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $r = Esperar ($motor.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    $pal = @()
    foreach ($l in $r.Lines) { foreach ($w in $l.Words) {
      $b = $w.BoundingRect
      $pal += @{ t = $w.Text; x = [int]$b.X; y = [int]$b.Y; w = [int]$b.Width; h = [int]$b.Height } } }
    @{ imagem = $img; palavras = $pal } | ConvertTo-Json -Compress -Depth 4
    $fluxo.Dispose()
  } catch {
    @{ imagem = $img; palavras = @(); erro = "$_" } | ConvertTo-Json -Compress -Depth 4
  }
}
