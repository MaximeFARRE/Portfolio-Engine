# Contrat OHLC ajusté — ADX et ATR P1

**Périmètre :** `ADX_14` et `ATR_PCT_14` du registre P1, calculés sur les
barres OHLC et corporate actions déjà stockées.

## Construction de l'OHLC cohérent

Le stockage conserve l'OHLC brut et les distributions/splits. Il reconstruit un
niveau de rendement total local `TR[t]` à partir du close brut `C[t]`. Chaque
composante OHLC de la séance est placée sur cette même échelle par :

`OHLC_ajusté[t] = OHLC_brut[t] × TR[t] / C[t]`.

Ainsi, le close ajusté est exactement `TR[t]`, et open/high/low restent
proportionnels au close de la même séance. Une ligne incomplète, un close nul,
ou un facteur indisponible rend l'indicateur indisponible ; aucune valeur n'est
remplie.

## Indicateurs

- ATR% 14 : True Range de Wilder, moyenne de Wilder sur 14 séances, divisée par
  le close ajusté courant ;
- ADX 14 : directional movement (+DM/-DM), +DI/-DI, DX puis lissage de Wilder
  sur 14 séances. L'ADX n'est disponible qu'après les deux phases de lissage.

Les deux indicateurs sont descriptifs et ne déclenchent aucune allocation ou
exécution. Ils reposent sur la convention de rendement total Yahoo locale déjà
documentée ; ils restent donc des données de recherche.
