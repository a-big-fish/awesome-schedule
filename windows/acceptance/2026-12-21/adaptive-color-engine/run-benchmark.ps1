param([string]$Baseline = 'be276d4', [string]$Sdk = '')
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../../../..')).Path
if (!$Sdk) { $Sdk = Join-Path $repo 'windows/.tools/dotnet/dotnet.exe' }
if (!(Test-Path -LiteralPath $Sdk)) { $Sdk = 'dotnet' }
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('portable-color-benchmark-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $tmp | Out-Null

$baselineSource = git -C $repo show "${Baseline}:windows/AwesomeInterview.NativeDemo/Desktop/PortableTextContrast.cs" | Out-String
if ($LASTEXITCODE -ne 0) { throw "Cannot read baseline $Baseline" }
$baselineSource.Replace('PortableTextContrast', 'BaselinePortableTextContrast') |
    Set-Content -LiteralPath (Join-Path $tmp 'BaselinePortableTextContrast.cs') -Encoding utf8
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Benchmark.cs') -Destination (Join-Path $tmp 'Program.cs')
$engine = [System.Security.SecurityElement]::Escape((Join-Path $repo 'windows/AwesomeInterview.NativeDemo/Desktop').Replace('\','/'))
$checks = [System.Security.SecurityElement]::Escape((Join-Path $repo 'windows/AwesomeInterview.NativeChecks').Replace('\','/'))
@"
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType><TargetFramework>net10.0-windows</TargetFramework>
    <UseWPF>true</UseWPF><ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable>
  </PropertyGroup>
  <ItemGroup>
    <Compile Include="$engine/PortableTextContrast.cs" Link="PortableTextContrast.cs" />
    <Compile Include="$engine/PortableColorAnalysis.cs" Link="PortableColorAnalysis.cs" />
    <Compile Include="$engine/PortableOklch.cs" Link="PortableOklch.cs" />
    <Compile Include="$checks/PortableContrastChecks.cs" Link="PortableContrastChecks.cs" />
  </ItemGroup>
</Project>
"@ | Set-Content -LiteralPath (Join-Path $tmp 'EngineBench.csproj') -Encoding utf8
& $Sdk run --project (Join-Path $tmp 'EngineBench.csproj') -c Release -p:NuGetAudit=false
exit $LASTEXITCODE
