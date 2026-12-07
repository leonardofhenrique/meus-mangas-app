param([string]$Acao = "encontrar", [string]$Caminho = "", [string]$Arquivo = "")
# Aparelho com KOReader ligado pelo cabo que aparece como DISPOSITIVO (MTP), sem letra
# de unidade: e reconhecido pela pasta do KOReader na memoria dele. Usa o Shell do Windows (o mesmo do Explorer). Saida: JSON (uma linha).
#   encontrar          -> {"achou", "nome", "armazenamento"}
#   listar  -Caminho a/b -> pastas e arquivos dessa pasta
#   cbz     -Caminho a/b -> todos os .cbz dentro dela (subpastas tambem), com o caminho relativo
#   copiar  -Caminho a/b -Arquivo C:\x.cbz -> cria a pasta (se faltar) e copia o arquivo para ela
#           (substitui o de mesmo nome); espera a copia terminar e devolve o tamanho la
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Saida($o) { $o | ConvertTo-Json -Compress -Depth 6 }

function Dispositivo {
  $sh = New-Object -ComObject Shell.Application
  $pc = $sh.Namespace(17)
  foreach ($i in $pc.Items()) {
    if ($i.Path -match '^[A-Za-z]:\\$') { continue }
    try { $f = $i.GetFolder } catch { continue }
    if (-not $f) { continue }
    foreach ($arm in @($f.Items() | Where-Object { $_.IsFolder })) {
      $nomes = @($arm.GetFolder.Items() | Where-Object { $_.IsFolder } | ForEach-Object { $_.Name })
      $adds = @($arm.GetFolder.Items() | Where-Object { $_.IsFolder -and ($_.Name -eq '.adds' -or $_.Name -eq 'applications') })
      $temKo = ($nomes -contains 'koreader') -or (@($adds | Where-Object { @($_.GetFolder.Items() | Where-Object { $_.Name -eq 'koreader' }).Count -gt 0 }).Count -gt 0)
      if ($temKo) { return @{ nome = $i.Name; armazenamento = $arm } }
    }
  }
  return $null
}

function Pasta($raiz, [string]$rel) {
  $atual = $raiz
  foreach ($parte in ($rel -split '[\\/]' | Where-Object { $_ -ne '' })) {
    $prox = @($atual.GetFolder.Items() | Where-Object { $_.IsFolder -and $_.Name -eq $parte })[0]
    if (-not $prox) { return $null }
    $atual = $prox
  }
  return $atual
}

try {
  $d = Dispositivo
  if (-not $d) { Saida @{ achou = $false }; exit 0 }
  if ($Acao -eq "encontrar") {
    Saida @{ achou = $true; nome = $d.nome; armazenamento = $d.armazenamento.Name }; exit 0
  }
  if ($Acao -eq "copiar") {
    $atual = $d.armazenamento
    foreach ($parte in ($Caminho -split '[\\/]' | Where-Object { $_ -ne '' })) {
      $prox = @($atual.GetFolder.Items() | Where-Object { $_.IsFolder -and $_.Name -eq $parte })[0]
      if (-not $prox) {
        $atual.GetFolder.NewFolder($parte)
        for ($k = 0; $k -lt 50 -and -not $prox; $k++) {
          Start-Sleep -Milliseconds 200
          $prox = @($atual.GetFolder.Items() | Where-Object { $_.IsFolder -and $_.Name -eq $parte })[0]
        }
        if (-not $prox) { Saida @{ erro = "nao consegui criar a pasta $parte no leitor" }; exit 0 }
      }
      $atual = $prox
    }
    $origem = Get-Item -LiteralPath $Arquivo
    $nome = $origem.Name
    $velho = @($atual.GetFolder.Items() | Where-Object { -not $_.IsFolder -and $_.Name -eq $nome })[0]
    if ($velho) { $velho.InvokeVerb("delete"); Start-Sleep -Milliseconds 500 }
    # 4 = sem janela de progresso; 16 = sim para tudo; 1024 = sem janela de erro
    $atual.GetFolder.CopyHere($origem.FullName, 4 + 16 + 1024)
    $limite = [DateTime]::Now.AddSeconds([Math]::Max(120, $origem.Length / 2MB))
    do {
      Start-Sleep -Milliseconds 700
      $novo = @($atual.GetFolder.Items() | Where-Object { -not $_.IsFolder -and $_.Name -eq $nome })[0]
      $tam = if ($novo) { [int64]$novo.Size } else { -1 }
    } while ($tam -ne $origem.Length -and [DateTime]::Now -lt $limite)
    Saida @{ achou = $true; copiado = ($tam -eq $origem.Length); tamanho = $tam }; exit 0
  }
  $p = Pasta $d.armazenamento $Caminho
  if (-not $p) { Saida @{ achou = $true; existe = $false }; exit 0 }
  if ($Acao -eq "listar") {
    $itens = @($p.GetFolder.Items() | ForEach-Object { @{ nome = $_.Name; pasta = [bool]$_.IsFolder; tamanho = [int64]$_.Size } })
    Saida @{ achou = $true; existe = $true; itens = $itens }; exit 0
  }
  if ($Acao -eq "cbz") {
    $lista = New-Object System.Collections.ArrayList
    function Andar($item, [string]$rel) {
      foreach ($i in $item.GetFolder.Items()) {
        $r = if ($rel) { "$rel/$($i.Name)" } else { $i.Name }
        if ($i.IsFolder) { Andar $i $r }
        elseif ($i.Name -match '\.cbz$') { [void]$lista.Add(@{ caminho = $r; tamanho = [int64]$i.Size }) }
      }
    }
    Andar $p ""
    Saida @{ achou = $true; existe = $true; cbz = @($lista) }; exit 0
  }
  Saida @{ erro = "acao desconhecida: $Acao" }
} catch {
  Saida @{ erro = "$_" }
}
