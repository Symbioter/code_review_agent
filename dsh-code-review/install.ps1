# Windows wrapper around install.py (same options: --profile, --dsh-home)
python "$PSScriptRoot\install.py" @args
exit $LASTEXITCODE
