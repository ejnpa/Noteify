#!/bin/bash

set -e


az funtionapp publish deployment source config \
    --name $FUNC_NAME \
    --resource-group $RG_NAME \
    --repo-url $REPO_URL \
    --branch $BRANCH \
    --manual-integration 
