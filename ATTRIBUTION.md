# Attribution

This project uses open-licence data only. The authoritative list, with addresses and retrieval dates,
is `config/sources.yaml`. Nothing from Google is used. No photograph is shipped.

The code is MIT-licensed (`LICENSE`). The data is not: it keeps the licences below, and so does anything
the pipeline derives from it, including the cell files a built viewer serves. The viewer shows a credit
line for that reason; keep it if you host a build.

- **Apur** (Atelier parisien d'urbanisme, opendata.apur.org): "BDCOM 2023", the survey of shops made with the Ville de Paris and the CCI
  Paris, under ODbL 1.0: the ground-floor premises OpenStreetMap has not got, and the house numbers of the places both have.
- **Ville de Paris** (opendata.paris.fr): arrondissement boundaries and administrative quarters; "Volumes bâtis" (buildings missing from
  BD TOPO); "Les arbres" (tree positions, genus and trunk girth).
  "Plan de voirie - mobiliers urbains" and "Éclairage public" (street furniture and street lamps).
  "Plan de voirie" pavements, central reservations and traffic islands (surveyed kerbs).
  "Terrasses et étalages : Autorisations" and "Stationnement sur voie publique - emplacements" (where
  terraces, parked cars and bicycle stands are).
  "Fontaines à boire" (where the Wallace fountains stand).
  "Marchés découverts" (the pitch, days, hours and length of stall front of each open-air market).
  "Espaces verts et assimilés" (which parks and gardens are fenced, which stay open at night, and the
  outline of those OpenStreetMap maps only as planted beds).
  "Ilots de fraîcheur - Espaces verts frais" (the hours each park and garden is open, day by day, over
  the running season).
  "Référentiel de comptages routiers", "Comptage routier - Données trafic issues des capteurs permanents"
  and "Comptage vélo - Données compteurs" (the stretches of street the City's sensors count, and the
  vehicles and bicycles counted there hour by hour over eight weeks: the usual week of each street).
  Open Database License (ODbL) 1.0.
- **IGN**: BD TOPO building footprints and LiDAR HD point clouds (building heights, ground model, trees and
  shrubs); BD ORTHO aerial photographs, used to classify ground cover only and not shipped.
  Licence Ouverte 2.0 (etalab-2.0).
- **OpenStreetMap**: street network, stations, road geometry, shops and restaurants. © OpenStreetMap contributors, ODbL 1.0.
- **Wikidata**: where public statues and busts stand, and what each is, shows and is made of. CC0 1.0.
- **Panoramax**: photo metadata (positions, dates, cameras) for the coverage audit. City photos are by
  Immergis pour la Ville de Paris under Licence Ouverte 2.0 (etalab-2.0); volunteer photos are by Panoramax
  contributors under CC-BY-SA 4.0 or Licence Ouverte 2.0.
- **Open-Meteo** (open-meteo.com): the current weather, temperature, snow depth and cloud cover in Paris (the sun's hours are worked out by the viewer itself), asked for by the
  viewer only when "Paris now" is chosen. Nothing of it is stored or shipped. CC BY 4.0; free for
  non-commercial use.
