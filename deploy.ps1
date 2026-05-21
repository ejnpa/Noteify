$NOME_FUNCAO = $args[0]
$NOME_RG = $args[1]
$GITHUB_REPO = "ejnpa/Noteify"

$FUNCTION_PROFILE = az functionapp deployment list-publishing-profiles --name $NOME_FUNCAO --resource-group $NOME_RG --xml

# Usar -f para formatar a string evita problemas com aspas
gh secret set AZUREAPPSERVICE_PUBLISHPROFILE_39A08FE917D5442C98A65B8E58E5FB8D -b "$FUNCTION_PROFILE" -R $GITHUB_REPO
