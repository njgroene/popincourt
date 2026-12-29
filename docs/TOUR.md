This illustrated tour follows a neighbourhood from the first survey maps to a walk through its streets.
It preserves the original README. For the current overview and build instructions, see the [README](../README.md).

<img src="../assets/icon.svg" width="64" height="64" alt="">

# popincourt

An ongoing project to build a digital twin of Paris from open data: the city as a place you can walk
through in a browser, laid out from public surveys and registers, keeping the hour, the weather, the
markets and the opening hours of the real one, and drawn in ink and watercolour on paper.

**[Walk around it in your browser →](https://njgroene.github.io/popincourt/)**

[![Boulevard Voltaire in the 11th arrondissement, as the viewer draws it on a sunny afternoon](screenshot.png)](https://njgroene.github.io/popincourt/)

It is built one arrondissement at a time, by a coding agent following a written brief, and every
arrondissement joins the same map. The 3rd, 4th, 10th and 11th stand so far: 9.3 km² of the city's 105.
The name is that of the quarter of the 11th where it began, round the Richard-Lenoir métro.

## Where it stands

| | |
|---|---|
| **Built** | The 3rd, 4th, 10th and 11th arrondissements as one map, walked without a seam: 16,040 buildings along 238 km of streets, 17,303 trees, 12,577 shops, galleries, cafés and restaurants, 92 parks and gardens, 11 open-air markets and 40 métro stations on 11 lines, in 549 cells of 150 m that the viewer loads as you walk |
| **Keeps up with the city** | The time and the sun in Paris, the weather, the open-air markets on their days, each shop and café by its own opening hours, the park gates by theirs, and on every street the traffic the City's sensors count there in a usual week |
| **Modelled by hand** | 95 landmarks (Notre-Dame and seventeen other churches, temples and synagogues, two railway stations, four town halls, the place des Vosges, the Archives nationales, Carnavalet and some thirty hôtels of the Marais and the île Saint-Louis, museums, two city gates, a covered market, statues and fountains) and 31 bridges; everything else is built by rule from the data |
| **Next** | Outwards from the centre, one arrondissement at a time |
| **Not there yet** | Nothing on a wall is surveyed: a front is a type of its period, chosen with the help of street photographs, not a portrait of the building. Courtyards are never photographed. Traffic is a usual week, not this minute's; there are no traffic lights and no trains running. No interiors. Paris only: the pipeline leans on the City's registers |

## What is in it

- **Real streets.** Buildings, roofs, kerbs, crossings, trees, street furniture, métro entrances,
  terraces, parked cars and bicycle stands sit where open data puts them, with shopfronts carrying
  OpenStreetMap names, blinds over the cafés and the blue street plaques on the corners. Where a
  railway runs above ground its tracks and platforms are drawn, behind a fence: the walker crosses
  them by the bridges.
- **Landmarks with their own shape.** Churches, town halls, the big venues and monuments are
  fitted to the LiDAR points over them, and a short hand-written file can refine or add one
  (ninety-five have one so far, among them Notre-Dame, the place des Vosges, the Hôtel de Ville, the
  Colonne de Juillet, the Gare du Nord and the Gare de l'Est, the Marché des Enfants Rouges, the Musée
  des Arts et Métiers, the Archives nationales and two city gates: see [custom models](#custom-models-landmarks-built-by-hand)). Every bridge has
  one. The bulk is measured; the detail on the walls is still drawn by rule.
- **Statues and Wallace fountains.** Every statue and bust Wikidata places on the map, and every
  Wallace fountain of the City's register, stands where the register says, as a plain stand-in. A
  statue whose sculptor died more than seventy years ago may be sculpted by hand to resemble it: the
  Monument à la République is the first.
- **Parks behind their fences.** Every public park and garden has its railing, its hedge and its
  gates, open by day and shut at night. Each garden is checked against the City's registers: one
  says which are fenced, another gives the hours posted at the gate for the season. Round the
  gardens of a promenade the railing is the low one, with the shrubs the LiDAR sees standing behind
  it. Playgrounds have their slides, swings and spring riders, boules grounds their plank border,
  courts their hoops and tables: plain stand-ins, set out by rule on the grounds OpenStreetMap maps.
- **Street life and sound.** Cars, vans, buses and cyclists on the lanes and walkers on the
  pavements, as many as the hour asks for by the City's counts; lamps and headlights at night;
  people watching the street from café tables and sharing benches in the gardens. You can hear
  traffic, rain, birds and the nearest church bells.
- **Drawn, not photographed.** No photo textures or photogrammetry, and photographs are never
  shipped.
- **Runs in a browser.** PlayCanvas on WebGL2 lets you walk in first person, with touch controls, a
  mini map you can zoom, open and jump around with, and buttons for the hour, the weather and the season.
- **The métro, to get about.** At the stairs of a station the map opens with every line you can board
  there; you tap a stop, a train pulls out and you come up at that station. See [below](#the-métro).
- **Markets on their days.** The open-air markets stand on their pitches on the days and at the
  hours the City gives, by the clock in Paris, or always if you ask. See [below](#the-markets).
- **Shops by their hours.** Each shop, café and restaurant opens and shuts by its own hours from
  OpenStreetMap: shutters down on a Sunday, lit windows on a winter evening, the terrace out only
  while the café is open. See [below](#opening-hours).
- **Fronts by their period.** IGN dates most buildings, so a house of 1840, a cut-stone block of
  1865, a brick one of 1905 and a slab of 1970 are each drawn as fronts of their time are, side by
  side as they stand in the street, and street photographs say which of them really is brick, how
  warm its wall is and how wide its bays. See [below](#fronts-by-their-period).
- **One clock: the time in Paris.** By default the map shows the hour and the weather as they are in
  Paris right now, with the sun where it really stands, the shadows it throws and the markets of the
  day. The clock can be set to another hour, and rain, snow, autumn or bare trees chosen. See [below](#hour-weather-and-season).

## How it grows

- **Run by an agent.** Nobody is expected to run the pipeline by hand: [AGENTS.md](../AGENTS.md) is the
  brief a coding agent follows to add an arrondissement, with what it may decide and what it must
  ask. One line starts it: "add the 4th arrondissement to this project, following AGENTS.md".
- **One arrondissement at a time, one map.** The city has one grid of 150 m cells. An arrondissement
  is built by itself on it from one config file ([docs/PIPELINE.md](PIPELINE.md)), with 100 m of
  ground round it, checked and looked at, then named in the map's config. The map is not built again:
  it takes each cell from the arrondissement that owns it, and neighbours share one sheet of ground, so
  a border street is level from one to the next. Adding an arrondissement costs its own build (a few
  minutes from disk) and under a minute for the map. A smaller outline works too (a disc round a métro station is a few minutes'
  build), which is how a change to the pipeline is tried before it goes over the whole map.
- **Open data only, and asked for.** IGN (LiDAR, footprints, aerial images), the City of Paris
  registers, OpenStreetMap, Wikidata and Panoramax, each under its own open licence. Nothing is
  downloaded before the person has seen a plan of it and agreed, and nothing is fetched twice.
- **What stays a person's.** Agreeing to a download, the review of how the fronts of each period are
  drawn, whether a landmark deserves a model by hand, and publishing.

Only the code lives on `main`; the pipeline downloads the data and never commits it. The `gh-pages`
branch holds the built map, cells included, as a single commit replaced on each update.

## How it is built

Fifteen pipeline stages build any area, then the viewer adds its look. They are shown below on the
quarter the project began with, Popincourt in the 11th, and on the Canal Saint-Martin where a stage needs water (full details in [docs/PIPELINE.md](PIPELINE.md)). Maps are drawn from interim files by
`uv run python -m pipeline.figures`; all but the outline, the ground and the cell map frame the same
280 x 210 m patch around the origin (here, boulevard Richard-Lenoir runs up the middle). The pictures
from the landmarks on come from the viewer (`cd web && node scripts/stages.mjs`).

**1. `district`, `osm`, `test_area`: where.** The arrondissement outline bounds the OpenStreetMap
extract. The config's outline sets the walkable area and origin (here, the hull of two métro stations
and two streets grown by 50 m, origin at one station), and every touching 150 m cell gets built.

![Outline of the arrondissement, the walkable area and the cell grid](stages/01_outline.png)

**2. `bdtopo`, `volumes`, `infill`: footprints.** IGN's surveyed footprints come first, plus low
buildings they miss (kiosks, courtyard sheds) from the City's volumes, only where LiDAR shows
something standing. IGN's footprints also carry the year most buildings date from; the `eras`
step sorts each building into one of eight periods, which its front is later drawn by
([below](#fronts-by-their-period)).

![Building footprints](stages/02_footprints.png)

**3. `lidar`: the ground.** Ground points form a 2 m grid, filled under buildings (here, only 28 % of
cells are measured). Orange marks cells more than 0.5 m off their surroundings, dropped as faults
(mostly courtyard slabs and ramps). In this example the ground sits at about 35 m and rises to 38 to
40 m towards the north-east; the darkest patches lie under large blocks, filled in rather than
measured.

![Ground model with contours and dropped faults](stages/03_ground.png)

**4. `heights`: one height per building.** Each building's height is the 90th percentile of LiDAR
points classified as building inside its footprint, above the ground underneath.

![Buildings coloured by height](stages/04_heights.png)

**5. `roofs`: the profile.** Where points rise more than 1 m inwards from a block's edge, the building
gets an eave, a mansard break and an upper roof height. White is a flat roof, or too few points to
tell. Only these three heights are measured; roof shape is drawn by rule.

![Buildings coloured by roof rise](stages/05_roofs.png)

**6. `trees`.** Position and genus come from the City's register; height and crown width come from
LiDAR vegetation points around each trunk. Red dots mark crowns LiDAR finds outside the register
(private gardens, courtyards).

![Trees with measured crowns](stages/06_trees.png)

**7. `kerbs` (read by `export`): the street.** The City's street plan gives pavements, reservations,
islands, separators and crossings as closed outlines. The plan has no carriageway layer, so the
carriageway is whatever those outlines leave over along roads OpenStreetMap maps for vehicles.

![Surveyed kerbs and the carriageway between them](stages/07_streets.png)

**8. `furniture`.** Every post, lamp, bin, bench and railing sits at its surveyed position. Object
type is guessed from each plan symbol's size and shape, so some are wrong: here, that curved row of
"bins" on the right is something else.

![Street furniture by kind](stages/08_furniture.png)

**9. `groundcover`.** Parks, pitches and play areas come from OpenStreetMap. Inside them and
courtyards, lawns and beds are classified from LiDAR vegetation and the IGN orthophoto, read only for
colour and never shipped.

![Lawns, beds, sand and play surfaces](stages/09_groundcover.png)

**10. `water`.** LiDAR's ground stops at the bank, so the ground model runs flat across a canal at the
height of its quays. The same survey measures the water: each stretch (a basin, a lock chamber) gets
the level of the returns off its surface, or off its floor where a chamber stood drained. The export
lays the water flat at that level, with a wall down from the bank and a timber gate where two levels
meet. On the Canal Saint-Martin that is 0.4 m under the quay in a basin and 4 m in a chamber. Open
water is closed to the walker: a bridge is the only way across.

![Two lock chambers, each at its measured level: the Récollets locks](stages/35_water_lock.png)

**10b. `railway`.** Where a railway runs above ground, OpenStreetMap has its tracks, the land they lie
on and the platforms. Here the pipeline stops copying the survey and designs the ground, because one
smooth ground model cannot hold a wall: beside a cutting it made the street sag towards the tracks
and turned a bridge into a hump. Every street of the map takes its level from the survey's returns on
its own axis (so a pavement no longer tilts towards a raised garden or a quay either), and near the
railway the ground is drawn on two levels: the streets run level to the edge of the cutting; the tracks lie on a bed of their own, ballast with two rails and a line of sleepers along
every track and a low slab for each platform. Where the two levels meet stands a retaining wall with
piers and a parapet low enough to look over, and where the tracks run in under a street the wall has
a dark mouth. The bed is closed to the walker, as open water is: one looks down at the tracks from
the street and crosses them by the bridges. An approximation that plays well is preferred here to
the letter of the data, and [the reference](PIPELINE.md) says what was given up. There are no
trains, signals or overhead wires.

![The cutting behind the Gare de l'Est from the track bed: retaining walls with piers, the streets level above them, two bridges](stages/82_railway_cutting.png)

![The same cutting from the street: level ground up to a parapet, the far wall and a bridge beyond](stages/83_railway_parapet.png)

![Where the tracks run in under a junction: mouths in the wall](stages/84_railway_mouths.png)

![The tracks behind the Gare du Nord: ballast, rails, sleepers, platforms](stages/74_station_nord_tracks.png)

![The tracks under the boulevard de la Chapelle: the bed runs on under the bridge's arches, the métro viaduct over its deck](stages/81_railway_under_bridge.png)

**11. `bridges`.** A bridge cannot be read off the data the way a house can: the ground stops at the
abutments, the footprints have no arch, and every bridge is its own design. So this step only finds
them (OpenStreetMap), and a hard rule does the rest: every bridge gets a model made by hand
([below](#bridges-by-hand)), and the build stops at this step while one has none. The Canal
Saint-Martin area has seven.

![A basin, a swing bridge and a footbridge, the locks beyond](stages/44_canal_above.png)

**12. `shops`.** Each shop, restaurant, café and bar in OpenStreetMap is sorted into twelve front types;
the export finds its nearest street front and gives it bays, paint and its name in lettering. The
`hours` step then reads each place's `opening_hours` into a weekly table, which the viewer opens and
shuts the place by ([below](#opening-hours)).

![Shops by front type](stages/10_shops.png)

A trade can have fronts of its own. Bakeries (`shop=bakery`, `shop=pastry`) are the first: twenty designs
drawn by rule in the shader from one table ([web/src/look.ts](../web/src/look.ts): `BK_A`, `BK_B`, `BK_C`, one
row a design: frame, paint, fascia, transom, riser, door, awning, what stands behind the glass, how it is
shut, its lamps). A shop takes one by its hash and the period of its building (`BK_PICK`), so a marble front
of the 1950s does not turn up under a house of 1840. Nothing is surveyed: a front is a type, not a portrait
of the shop. `cd web && node scripts/sheet.mjs` draws the sheets below with the viewer's own shader.

![The twenty bakery fronts, by day](design/boulangeries_day.png)

Galleries, print dealers and framers (`shop=art`, `tourism=gallery`, `shop=frame`) have sixteen fronts.
One shows a single canvas across a white wall, another a whole salon in two rows. A print rack,
mitred frame samples and bronzes on plinths fit in a single bay. The shader invents every work from
a few washes or a solid silhouette. The shop's name comes from OpenStreetMap, or reads GALERIE.
The works stay behind the glass [after closing](design/galeries_shut.png). While the gallery
is open [at night](design/galeries_night.png), each work has its own pool of light.
From `web/`, run `node scripts/sheet.mjs ../docs/design galleries` to draw the three sheets.

![Sixteen gallery fronts by day](design/galeries_day.png)

Another twenty-four trades share a table of window displays. A florist sets out zinc pails, a
bookseller a box of books, a butcher hangs cuts above the marble. The trade comes from OpenStreetMap
or, where it is missing, from Apur’s survey. Each has three fronts, picked by the building’s period
and the shop’s hash. The displays are drawn by rule. A shop with no name can say FLEURS or LIBRAIRIE.
[After dark](design/metiers_night.png) the lamps pick out the wares. [At closing](design/metiers_shut.png)
a bookseller takes in the box and leaves a dark window, a butcher rolls down a shutter.
Run `node scripts/sheet.mjs ../docs/design trades` in `web/` for the sheets.

![Twenty-four trades by day](design/metiers_day.png)

**13. `streetlife`.** Parking bays, bicycle parking and terrace permits come from the City's
registers. Positions are surveyed; how many bays hold a car is drawn by lot, with cars laid out by
rule along the kerb.

Café tables follow the building line around corners, spread out on wide pavements or stand
behind a rail in the parking lane. The permit supplies dimensions. The drawing guesses the rest,
including striped blinds, the shade of nearby trees and the choice of chairs. Closed terraces
are left out. See the [nine layouts](design/terraces-layouts.png), [eight sets of furniture](design/terraces-furniture.png)
and [six views in the 11th](design/terraces-streets.png).

![Parked cars, bicycle parking and terraces](stages/11_streetlife.png)

**14. `landmarks`.** IGN names the churches, the town hall, the big venues and the monuments. Each
gets a model fitted to the LiDAR returns over it, so its bulk, towers and roof are measured; what is
on its walls is still drawn by rule. Here, the Cirque d'Hiver comes out as a drum under a low cone.

![A landmark fitted to LiDAR: the Cirque d'Hiver](stages/17_landmark_fitted.png)

### Custom models: landmarks built by hand

Where the fit falls short you can model a landmark by hand. This step is optional: a file in
`config/landmarks/` names the landmark and lists a few solids in metres (round "spindles" given as
radius against height, boxes with a flat, pyramid, gable or mansard top, tapering "limbs" between two
points, plain "figures", and for bridges strips, stairs and railings), each in a material such as
stone, bronze, gilt, glass, tile or a paint colour. Two commands help you write one:

```
uv run python -m pipeline.landmarks profile "Colonne de Juillet"   # its measured radius at each height
uv run python -m pipeline.landmarks draft "Colonne de Juillet"     # the fit, written out as a file to edit
```

The Colonne de Juillet (in the whole-arrondissement build, not in Popincourt) is done that way, from
its measured heights and radii: [config/landmarks/colonne_de_juillet.yaml](../config/landmarks/colonne_de_juillet.yaml).
The numbers are meant to come from the LiDAR returns, not from photographs or drawings.

![A landmark built by hand: the Colonne de Juillet](stages/18_landmark_hand.png)

A file can also add a landmark IGN does not list, by giving the point it stands on. The Monument à
la République is done that way: [config/landmarks/monument_a_la_republique.yaml](../config/landmarks/monument_a_la_republique.yaml).
Its sizes and positions (the drum, the column, the three seated figures, the lion, the raised hand
25 m up) are read off the LiDAR returns; what each part is comes from published descriptions of the
monument. It is a stand-in made of simple solids, not a likeness.

![A landmark placed by hand: the Monument à la République](stages/19_landmark_placed.png)

Three more are done by hand in the whole-arrondissement build. Le Triomphe de la République at place
de la Nation replaces a fit that could only be a lathe-turned block: an oval base, a chariot, two
lions and seven figures, laid out from the few hundred returns there are and from published
descriptions of the group ([le_triomphe_de_la_republique.yaml](../config/landmarks/le_triomphe_de_la_republique.yaml)).
Its people are `figure` solids: a pose, a height and a place, drawn as the same plain stand-in the
statues below use.

![A group built from figures: Le Triomphe de la République](stages/22_landmark_group.png)

The two Colonnes du Trône are one file stood at two points, every size read off the returns of both
columns, which agree to 0.2 m ([colonnes_du_trone.yaml](../config/landmarks/colonnes_du_trone.yaml)).

![One model at two places: the Colonnes du Trône](stages/23_landmark_twin.png)

And a file can add to a fit rather than replace it. The Cirque d'Hiver keeps its fitted drum and cone
and gains its lantern, a cornice, a column at each of its twenty corners and the porch
([cirque_d_hiver.yaml](../config/landmarks/cirque_d_hiver.yaml)).

![A fit with parts added by hand: the Cirque d'Hiver](stages/24_landmark_added.png)

One rule goes with the hand step: **an area's town hall gets a hand model.** A fit gives a town hall
its bulk and nothing of its front, and it is the one public building every arrondissement has. The
`landmarks` step names any town hall that still stands on its fit (in its output, and under
`hand_model_wanted` in `landmarks_stats.json`); it does not stop for it. For a building, a third
command draws what there is to measure, the LiDAR heights as a picture with a metre grid in the
building's own frame:

```
uv run python -m pipeline.landmarks plan "Mairie de Paris - 11e Arrondissement"
```

The Mairie du 11e is done that way ([mairie_du_11e.yaml](../config/landmarks/mairie_du_11e.yaml)). The
fit had read it as one ring under one roof. The file gives it its front block with a mansard roof and
the clock tower on the ridge, the two splayed wings, the back wing, the stair hall in the courtyard and
its twenty-six chimneys, all read off the returns. A building needs a little more than a monument does:
a box can carry a roof that climbs to a smaller outline (`roof: taper` to a `cap`, or `roof: hip` by
`steps` in from every side), and its walls can be a town hall's (`walls: arcade` for round-arched
doors under tall arched windows, `walls: civic` for a window on each of two tall floors), which the
viewer draws. How many doors and windows the front has, and the columns between them, come from two
photographs looked at as reference; nothing of a photograph is in the model.

![A town hall built by hand: the Mairie du 11e](stages/25_landmark_town_hall.png)

The rule did its work in the next area. The Canal Saint-Martin build reported the town hall of the
10th as wanting a model, and it got one ([mairie_du_10e.yaml](../config/landmarks/mairie_du_10e.yaml)):
a block between four streets that is not square, a pavilion at each corner, steep slate roofs with
stone dormers, and the eight-sided belfry to 52.6 m. Of the highest LiDAR returns over the building,
95 in 100 lie within half a metre of the model when 0.3 m of sideways play is allowed, 80 in 100
straight down (the roofs are 74 degrees steep, so a hand's width sideways is metres of height). Four photographs gave what the survey cannot: five
arched doors, five tall windows between columns, the clock, that the belfry is lead and not stone.

![The town hall of the 10th from above](stages/40_town_hall_10e.png)

![Its front on the rue du Faubourg-Saint-Martin](stages/41_town_hall_10e_front.png)

Three more buildings of the 11th are done the same way, each from its LiDAR plan and two or three
reference photographs. Saint-Joseph des Nations had a fit with the right bulk and nothing of its
front: the file gives it the tower with its two ledges, the eight-sided spire to 50 m between four
turrets, the three doors, the transept, the buttressed aisles, the round apse and the hall behind
([eglise_saint_joseph_des_nations.yaml](../config/landmarks/eglise_saint_joseph_des_nations.yaml)).

![A church built by hand: Saint-Joseph des Nations](stages/26_landmark_church.png)

From the street it is the front that counts: the three doors, a round window over each side door,
the two tall windows and the clock on the tower.

![Saint-Joseph des Nations from the street](stages/30_landmark_church_street.png)

Sainte-Marguerite is the district's oldest church and the least regular: a pedimented front on the
street, a low nave whose roof climbs in three pitches, a much higher crossing and choir behind it,
arms and chapels of different heights and a slate-hung bell tower on the south side
([eglise_sainte_marguerite.yaml](../config/landmarks/eglise_sainte_marguerite.yaml)).

![An old church built by hand: Sainte-Marguerite](stages/27_landmark_old_church.png)

![Sainte-Marguerite's front on rue Saint-Bernard, the tower behind](stages/31_landmark_old_church_front.png)

The Bataclan is known by its painted front, which no fit can give: the file builds it from flat bands
of colour over a wall, with the balcony, the café's canopy, the tiled roof and the attic where the
LiDAR has them, and the long hall behind, skewed to the boulevard
([le_bataclan.yaml](../config/landmarks/le_bataclan.yaml)). There is no lettering on it and nothing of a
photograph in it; the photographs gave the counts and which colour goes where.

![A theatre front built by hand: the Bataclan](stages/28_landmark_theatre.png)

![The Bataclan from above: the front building and the hall behind it](stages/32_landmark_theatre_above.png)

#### Railway stations, by hand

A second rule: **a mainline railway station gets a hand model.** The fit cannot make one. IGN's table
of named places holds no stations, and it maps a station as a dozen footprints (front buildings,
halls, platform roofs), so left alone it is drawn as a dozen houses with the windows of their
period. The `landmarks` step finds the stations in OpenStreetMap and names each one that has no file
(`python -m pipeline.landmarks stations` lists them); it does not stop the build.

A station's file is the largest an area asks for. It names the station, stands at a point, and gives
a `site`: the ground of all the station's buildings, on which every mapped footprint gives way to the
model. The plan, each eave and ridge, the halls' roofs and the platform roofs are measured in the
LiDAR returns (`python -m pipeline.landmarks plan "<station name>" <axis> <reach>` draws them in the
file's frame); what the parts are comes from what is published about the building, and each file's
header says which is which and what is a guess. `mirror` and `row` keep a long symmetrical front
short, and two walls are a station's own: `glazed` (tall round-headed bays of glass in iron bars) and
`fan` (an arcade of doors under one great half-round window).

[gare_du_nord.yaml](../config/landmarks/gare_du_nord.yaml): the stone front on the square with its
stepped gable, the great arch and the two smaller ones, the end pavilions, the train hall behind
with its side halls, the range along the west flank and the glass hall of 2001. The figures on the
skyline are plain stand-ins where the returns show something standing; the statues lower on the
front, the clock and the lettering are left out. The glass hall is the one part drawn with the help
of photographs (two street views already on disk for the `fronts` step, looked at and not kept):
clear glass in a pale frame, which a wall can ask for with `walls: curtain`.

![A station built by hand: the Gare du Nord from its forecourt](stages/72_station_nord_front.png)

![The Gare du Nord from above: the front, the train hall and the tracks behind](stages/73_station_nord_above.png)

![The glass hall of 2001 beside the old front](stages/79_station_nord_glass_hall.png)

The halls are open to the tracks at the back, as they are in fact: a hall is a solid only where its
concourse is, and behind that a roof on its walls and on posts, so the rails and platforms of the
`railway` step run in under it.

![The train hall of the Gare du Nord from the tracks: open at the back, the rails running in](stages/80_station_nord_halls_open.png)

[gare_de_l_est.yaml](../config/landmarks/gare_de_l_est.yaml): two halls with rounded roofs and a
half-rose window each, the wings and the arcaded middle block between them, the awning along the
whole front, the hall across the platforms and fourteen platform roofs on their posts under thirteen
gantries. The tracks and the platforms under those roofs are not in the file: they come from the
`railway` step, like every track of the area.

![The Gare de l'Est: the west hall's front](stages/75_station_est_hall.png)

![The Gare de l'Est from above](stages/76_station_est_above.png)

![The platform roofs of the Gare de l'Est over its tracks and platforms](stages/77_station_est_platforms.png)

A model this wide is not put into one cell of the grid, which the viewer would load only from 300 m:
the export sorts its solids into the cells they stand in, so a platform roof is there when one
stands beside it.

#### Bridges, by hand

The third rule is a hard one: **every bridge gets a hand model**, and the build does not go past
the `bridges` step while one has none. A first file is drafted from the survey
(`python -m pipeline.bridges draft <way id>`: the span, the deck's heights, its width and what stands
along its edges are measured; what is under the deck is set by rule) and then corrected by whoever
runs the pipeline, after a look at the bridge in the viewer. A
bridge's file is written in the bridge's own frame, along it and across it, and uses three more
solids: a `ribbon` (a strip that follows a line of heights: a deck, an arch rib), `stairs` and a
`railing`. The heights come from the LiDAR returns along the bridge's axis: where the steps start,
the half-landings, where the walkway begins, its crown.
[passerelle_maria_schneider.yaml](../config/landmarks/passerelle_maria_schneider.yaml) is an iron
footbridge of the canal done that way, 4.5 m above the quay at its crown.

![A footbridge built by hand: Passerelle Maria Schneider](stages/36_bridge_footbridge.png)

A bridge's file also says what is walked on (`walk`): the deck, each flight of steps, each landing,
as rectangles with a line of heights. The viewer stands the walker on them, and the export closes
their edges with a wall wherever they stand clear of the ground, so the only way on is where the
steps meet the quay. Passerelle Emmanuelle Riva shows why that is a list and not one line: its stone
landings are reached by steps that run along the quay, northwards on one bank and southwards on the
other ([passerelle_emmanuelle_riva.yaml](../config/landmarks/passerelle_emmanuelle_riva.yaml)).

![A landing and its steps along the quay: Passerelle Emmanuelle Riva](stages/37_bridge_steps.png)

![On the walkway, 4.6 m above the quay, looking up the canal](stages/38_bridge_deck.png)

The canal's two road bridges are level with the quays and need little: a deck, a pavement each side,
a girder and a railing ([pont_helene_duc.yaml](../config/landmarks/pont_helene_duc.yaml), a swing bridge
drawn shut). What is by rule on all seven: the railings' bars, the ribs, the colour of the ironwork.
`node scripts/walk.mjs <area> x:y x:y ...` (in `web/`) walks a route in the built viewer and prints
the height the walker stood at, which is how each crossing was checked.

![A road bridge level with the quays, a footbridge beside it: Pont Hélène Duc](stages/39_bridge_swing.png)

Not every odd fit wants a hand model. The Église du Bon Pasteur came out 5.5 m high with a slate roof
and a rose window too big for its wall. The height was right: it is a 1972 church sunk into the
grounds of a housing estate, and its roof is a garden. Two rules in the fit now cover such a church
anywhere: a gable end gets a rose only where the wall can hold one, and a flat roof whose returns the
survey classes as vegetation is drawn as a roof garden, over plain walls. Its file adds one thing, the
door on the sunken forecourt ([eglise_du_bon_pasteur.yaml](../config/landmarks/eglise_du_bon_pasteur.yaml)).

| As first fitted | With the two rules and its door |
| --- | --- |
| ![The Bon Pasteur as first fitted: a rose window cut off by the ground](stages/33_roof_garden_before.png) | ![The same wall now: plain, with a door](stages/34_roof_garden_after.png) |

![A roof garden found by the fit: the Église du Bon Pasteur](stages/29_landmark_roof_garden.png)

**Statues (`statues`, run just before `landmarks`).** Wikidata lists public sculptures with a position,
what each is (statue, bust, equestrian statue), what it shows and what it is made of; the City's
drinking-fountain register lists the Wallace fountains. That is enough to say where a statue stands
and roughly what kind of thing it is, and nothing more: neither register holds a shape, and LiDAR does
not see a statue under trees. So each one is a stand-in made of the same solids as a hand landmark: a
stone pedestal and a plain figure in one of a few poses (standing, seated, kneeling, a bust, a rider),
in bronze, stone or marble as the register says. Sizes, most poses and the way it faces are by rule.
None is a likeness. A short file, [config/statues.yaml](../config/statues.yaml), corrects one statue at a
time where more is known: Le Botteleur kneels over his bundle of hay because descriptions of it say so.

![A statue from the register: Le Botteleur, square Maurice-Gardette](stages/20_statue.png)

In the 11th that gives six statues and busts, the two mounted figures beside the Cirque d'Hiver's door
and nine Wallace fountains. Works that are gone, plaques and reliefs on walls, and sculptures that are
not figures are left out, each with its reason in `statues_stats.json`.

![A seated statue and a Wallace fountain, esplanade Roger-Linet](stages/21_statue_fountain.png)

**15. `export`: the cells.** Everything above is cut on the 150 m grid into one meshopt-compressed
GLB file per cell (triangles and shipped size shown), alongside collision outlines and a height field.

![Cells with triangle counts and sizes](stages/12_cells.png)

In the viewer with the look switched off (`?look=0`), cells hold geometry and a class per vertex,
nothing else.

![The exported geometry from above, unshaded](stages/13_cells_above.png)

**16. The look (viewer, not pipeline).** The same cells through [web/src/look.ts](../web/src/look.ts):
ink outlines, washes by class, and every window, door and shopfront drawn in the shader, each
front by the rule of its building's period.

![The same view with the ink-and-watercolour look](stages/14_look_above.png)

Here, on foot at the origin, without and with the look:

![Street view, unshaded](stages/15_street_grey.png)

![Street view with the look](stages/16_street_look.png)

## Hour, weather and season

The map has one clock: the day and the time in Paris ([web/src/clock.ts](../web/src/clock.ts)). The
button top left shows it, and the light, the sun and its shadows, the moon, the season of
the trees, the [markets](#the-markets) and the [shops](#opening-hours) all go by it. It starts on Paris as it is, running with
the real time wherever you are. The button opens a sheet that sets it to an hour of today instead (a
slider, or Day at eleven in the morning, Dusk a quarter of an hour before sunset, Night at eleven at
night). Under the button, always on screen, are the weather (clear, rain, snow) and the season
(summer, autumn, winter: the trees in leaf, turning, bare), which change without touching the clock,
and one button, **Now**, that puts the hour, the weather and the season back to those of Paris.
`?when=thu-0930` in the address stops the clock at a day of this week and an hour. None of it
changes the model: the same cells are washed differently by the shaders
([web/src/sky.ts](../web/src/sky.ts) chooses, [web/src/look.ts](../web/src/look.ts) draws).

An address can also ask for a look, `?sky=night-rain` or `?sky=dusk-snow-bare`. That is a fixed
light, meant for pictures: it is the same whatever the date it is taken on.

By day the sun is out. Buildings, landmarks and trees throw their shadows across the street and up the
fronts opposite; the sunny side of a street takes a warm wash and the shady side a cool one. The sun
stands where it does over Paris at the clock's minute, worked out from the date and the hour, so a
winter noon has long shadows and a June evening lights the fronts that face west; it rises and sets
when it does that day. Only a picture asked for with `?sky=day` has a sun of its own, a mid-afternoon
one in the south-west. The sky overhead is a pale blue wash and the clouds are
the paper left bare; they drift, and under "Paris now" there are as many as the weather service
reports. Under a full lid of cloud, in rain and in snow, there is no sun and there are no shadows.

![Day: the Monument à la République and its shadow, a blue sky with clouds](sky/day.png)

The shadows cost two texture reads per pixel. The pipeline ships one small picture of the area from
above, the height of every roof on a 2 m grid ([pipeline/shade.py](../pipeline/shade.py)); for a given
sun the viewer sweeps it once ([web/src/sun.ts](../web/src/sun.ts)) and gets, for every 2 m, the height
below which one stands in shadow. No shadow map is rendered.

At night the wash turns deep blue and the light comes from where it really stands: every street lamp
in the city's lighting register throws a warm pool on the ground and walls around it, and one light
hangs over each métro entrance. Shop signs stay lit, and so do the métro signs and the red lamps of
the Art Nouveau entrances. Which windows are lit is drawn by lot. The monuments are floodlit, as
the City lights them: churches, town halls, stations, the city gates, the Colonne de Juillet and the
Monument à la République stand in a warm white wash from the ground up among dark houses, from dusk
until one in the morning. On a clear night there are stars
and a moon, fixed in the sky as you turn; the moon shows the phase of the clock's day (its place
in the sky is not computed).

![Night: lamp light on the pavement, lit windows, a lit métro entrance, stars and a crescent moon](sky/night.png)

At dusk the sun is low in the west: long shadows, orange light on what still catches it, and the first
lamps and windows.

![Dusk: a low sun at the end of a street](sky/dusk.png)

Rain darkens and cools the paving, leaves puddles that show the sky, and runs down the sheet as short
strokes lifted out of the wash.

![Rain](sky/rain.png)

Snow is bare paper: it lies on whatever faces up, and the carriageway stays half clear. Bare trees
are drawn as their twigs only.

![Snow, with bare trees](sky/snow.png)

![Autumn](sky/autumn.png)

**Paris now** lets the clock run and adds the sky over Paris: rain, snow or cloud from the current
weather, and the trees from the month. It is what a visitor sees first. The weather is asked of
[Open-Meteo](https://open-meteo.com/) from the visitor's browser, at most every ten minutes and only
while this choice is on; pick anything else and the page asks for nothing. The hour itself needs no
one: sunrise and sunset are worked out in the page. `node scripts/clock.mjs <outdir> [area]` (in
`web/`) checks the clock in a headless browser: the real time on a first visit, light and markets
following a set hour, and the fixed light of a script's picture. Open-Meteo's free service is for non-commercial use, so a commercial build should drop this
choice or use a key.

## The métro

The stations are in OpenStreetMap, with their stairs, their tracks and the number of the line each
track carries. The `transit` step reads from that, with no new download, which lines call at each
station of the area and in what order the stations lie along each line, and finds for each station
a spot on the pavement at the head of one of its stairs where the path check says a walker can
stand.

In the viewer a button comes up near a station's stairs (or press E). It opens the overview map as a
métro map: the streets go pale, every line one can board at that station lies across them in an ink
of its own, with its number at both ends, and you tap your stop. Where the stops crowd, a name that
finds no room is left out until you zoom in.

![The five lines of République across the map](stages/46_metro_map.png)

A train pulls out of the station you are leaving, and you come up at the other one, at the head of
its stairs and facing away from them.

![The train leaving Père Lachaise](stages/47_metro_train.png)

Stops those lines have in other areas of the build are listed under the map, and choosing one
opens that area at that station; `?station=<name>` starts there as well. On the plain overview a
tap on a station rides to it when one line joins it to the station you are standing at. The lines
are known by their numbers only, and the train and the platform are plain drawings of no particular
make: no livery, no signs but the station's name. Stations just outside an area's outline
(République or Bastille for the 11th) are not part of it yet. `node scripts/metro.mjs <outdir>
[area]` (in `web/`) rides through all of this in a headless browser and checks where the walker
ends up, and that button, note, sheet, menus and map lie clear of each other; `PHONE=1`, `PHONE=land`
and `PHONE=small` do it on a phone-sized touch screen, upright, on its side and small.

## The markets

The City publishes its open-air markets: the pitch each one takes up, the days it is held, its
hours on weekdays, Saturdays and Sundays, what it sells, and how many metres of stall front it
has. The 11th has six, all on the central reservations of its boulevards but one. The `markets`
step reads that register (one small request, a line of its own in the download plan) and lays the
stalls out by rule, since the register stops at the pitch: rows along the boulevard, two facing
each other across an aisle, placed across the width where the most stalls fit between the trees,
lamps, benches and parked cars already drawn, with a passage every forty metres and no more front
than the register gives.

![Marché Bastille, in an aisle](stages/48_market_aisle.png)

![Marché Popincourt on the boulevard Richard-Lenoir, under bare trees](stages/49_market_above.png)

![How the stalls are fitted on a pitch](stages/53_market_layout.png)

A market is not part of the street the rest of the week, so its stalls are a file of their own,
which the viewer adds when the market is held and takes away after. "Held" goes by the day and the
hour in Paris: Marché Bastille is there on Thursday and Sunday mornings and the boulevard is bare
on a Monday. On a pitch, a small card says which market stands there, on which days and at what
hours, and whether it is open now:

![The boulevard de Belleville on a day without its market](stages/51_market_closed.png)

The eye on that card (or the key K, or "Markets always" at the foot of the hour and weather menu)
shows every market outside its hours too, and hides them again. The choice is remembered.

![The same place with the stalls up](stages/52_market_shown.png)

Stalls stop the walker for as long as they stand; the pitches are on both maps, fuller while the
stalls are up. `?markets=always` sets the choice from the address, and `?when=thu-0930` stops the
clock at a day and an hour, to see a given market. The stalls are plain stand-ins: no trader's
name, no lettering, nobody behind the table, and how many of them turn up on a given morning is
not something the register says. The pitch in the register is the whole reservation from kerb to
kerb; the stalls drawn on it cover about a quarter of that. Where the drawn street leaves less
room than the register's length of front (trees and parked cars on a narrow reservation), fewer
stalls are drawn and the build report says how many metres of each. `node scripts/markets.mjs
<outdir> [area]` (in `web/`) checks all of this in a headless browser, on a desktop and on three
sizes of phone, down to a tap on the eye made while a thumb rests on the screen to walk.

![The organic market, place du Père-Chaillet](stages/50_market_square.png)

## Opening hours

A street is not the same place on a Tuesday morning, a Sunday morning and at half past ten at night,
and most of the difference is which doors are open. OpenStreetMap carries `opening_hours` for a good
part of the shops, cafés and restaurants: in the 11th, 1,951 of the 4,349 places in the outline. The
`hours` step ([pipeline/hours.py](../pipeline/hours.py)) reads each value into a weekly table, with no
new download: weekday lists and ranges, several openings in a day, closing past midnight, days off.
Public holidays are not known to it, and 18 values it could not read (most say "by appointment" or
"closed for now" in words).

A place with no hours of its own takes those of another place of its kind in the same area, picked
by its OpenStreetMap id. The street then opens and shuts as unevenly as it does in fact, and no kind
of shop keeps one made-up timetable; but for those 2,195 places the hours are a likely week, not
their own. Vacant premises keep their shutter down.

![A Tuesday morning](stages/54_hours_tuesday.png)

![The same street on Sunday morning](stages/55_hours_sunday.png)

The viewer keeps the one clock, so nothing in the cells changes with the hour. Each front, each
letter of a name and each terrace table carries the number of its place, and a small texture says
which numbers are open this minute ([web/src/hours.ts](../web/src/hours.ts)). A shut shop pulls a
rolling shutter down (two shops in three; one café or restaurant in three) or leaves a dark window,
takes in its awning and its door curtain, and is not lit at night. An open one is lit, so a winter
evening shows the whole street at once and the small hours only the bars. The windows of the flats
above follow the hour too: most are lit in the evening, hardly any at four in the morning.

![Half past six on a winter evening](stages/56_hours_evening.png)

![The same street at half past ten](stages/57_hours_late.png)

The City's terrace permits say where a terrace stands, not whose it is, so each terrace goes with
the nearest café, bar or restaurant within 15 m, and a shop's pavement display with the nearest
shop. Its tables are out, and in the walker's way, only while that place is open. In the 11th 1,220
terraces found their place; 118 found none and keep a plain 8:00 to 23:30.

![A bar open: its tables out](stages/58_terrace_out.png)

![The same bar on its closing day](stages/59_terrace_in.png)

`?when=sun-1100` shows any hour of the week. A picture taken by a script that names no hour shows
every place open, as before. `node scripts/hours.mjs <outdir> [area]` (in `web/`) checks the count
of open places against the tables at three hours, a front lit and then dark, and a terrace that
stops the walker at lunch and not before dawn. `hours: false` in an area's config leaves the step
out.

### At the tables, on the benches, on the hour

The little round tables have two chairs side by side facing the street. At lunch and again at
the apéritif most are taken. A few people stay under a striped blind in the rain. There are fewer
in winter, in coats and scarves. On a bench there may be two people turned towards each other,
one on their own or nobody. When the gates shut, the garden is empty. Who sits where is drawn by
lot. The City counts passing traffic but has no count of anyone sitting down.

On the hour the nearest church towers strike the time, once more at the half hour. Notre-Dame has
the deepest bell. The viewer makes the sound from a handful of tones and places it to the left or
right as you turn. The silence from 22:00 until 08:00 is a rule of this map. The bells' pitches and
hours are guesses. The note button or N silences the whole street.

## Fronts by their period

Nothing on a wall is surveyed: every window, balcony and door is drawn in the shader by rule. With
one rule for all, a street of the 11th came out as one house repeated, when in fact a faubourg
house of 1840, a cut-stone block of the 1860s, a brick one of 1905 and a slab of 1970 stand side by
side. IGN's BD TOPO, already on disk for the footprints, gives most buildings the year they date
from (`date_d_apparition`). The `eras` step ([pipeline/eras.py](../pipeline/eras.py)) sorts each
building into one of eight periods, cut where Paris fronts change, with no new download:

| Period | Years | How its front is drawn |
|---|---|---|
| faubourg | to 1850 | whitewashed plaster, narrow bays, tall windows with a guard bar, shutters on one front in two, a slim cornice; one roof in three tiled |
| Haussmann | 1851 to 1870 | pale cut stone with a channelled ground floor, French windows in outlined stone surrounds, a shelf on two small brackets over those of the main floors, a balcony on brackets along the second floor and one on a cornice of small blocks along the top floor, each with its shadow on the wall, folding shutters on one front in four |
| fin de siècle | 1871 to 1894 | the same order in plainer stone or plaster, an iron guard at every window, folding shutters on one front in two |
| 1900 | 1895 to 1914 | stone still, or brick with stone bands where the building is seen to be brick (one front in three by lot where no photograph was read at all); arched window heads, a balconet here and there |
| interwar | 1915 to 1939 | render, or brick where it is seen to be, wide three-light windows, flat bands, balconies with solid fronts |
| modern | 1940 to 1974 | a concrete grid: glazing from post to post over coloured spandrels, or a balcony along each floor; a flat roof |
| late | 1975 to 1999 | pale cladding with its joints, square windows, loggias |
| contemporary | since 2000 | tall glazing unevenly spaced behind glass guards, coloured panels, battens |

![The buildings of the 11th by period](stages/60_eras_map.png)

The period also sets the width of a bay (1.9 m for a faubourg house, over 3 m for a slab) and the
height of a floor, the colour of the wall, and what the ground floor does: a carriage door on the
wider bays up to 1914, a glazed hall door since.

![Three periods side by side: a front of about 1900, a faubourg house with its shutters, cut stone](stages/61_eras_street.png)

![Before 1850: whitewashed plaster, narrow bays](stages/62_era_faubourg.png)

![A front dated 1869: balconies along the second floor and the top one](stages/63_era_haussmann.png)

![Dated 1913: stone, as nearly every front of those years in the 11th turns out to be](stages/65_era_1900.png)

![A slab dated 1969](stages/67_era_modern.png)

![Dated 2002](stages/69_era_contemporary.png)

The windows of each period light up at night like any others:

![The same three fronts at half past eight](stages/70_eras_evening.png)

**Floors.** IGN also counts the levels of most buildings (`nombre_d_etages`: the ground floor counts,
and so do the floors in the roof). Less the ground floor and the levels the measured roof makes room
for, that is the number of floors on the wall, and the export keeps it where it gives floors 2.45 to
3.75 m high against the measured wall: 4,278 of the 8,071 buildings drawn in the 11th. Those fronts
have as many rows of windows as the building has floors; the others are divided by the usual floor
height of their period. Where the count fits, a floor is about 3.0 m high in every period before 1940.

**Read from photographs.** Each period's rule has a few variants: brick or stone, four washes of
wall, four widths of bay. A building used to draw its variant by lot. The `fronts` step
([pipeline/fronts.py](../pipeline/fronts.py)) now looks at the building itself. From
[Panoramax](https://panoramax.fr)'s catalogue it chooses, without downloading anything, the
photographs taken all round that stand 4 to 30 m in front of a street front, nearly square to it,
with nothing built in the way and as few tree crowns as possible, and no more of them than the
area's allowance (900 per km²). It fetches those at 2048 pixels, sets each front square (the
footprint says where the wall stands, the roof profile how high), and reads it with plain image
arithmetic: the wall's colour is the commonest tone between the windows, leaves and sky left out;
the bays are the beat of dark and light along the wall. Red brick is told by its colour; the wash
is the one that stands among the period's washes where this wall stands among the period's read
walls (warmer, greyer, paler), so no camera's cast matters; the bay width is the one that gives
the front the number of bays counted. The export then makes the building's lot fall on that variant.

![A front read as brick from its photographs, between fronts read as stone](stages/71_front_read.png)

In the 11th: 1,759 photographs (0.53 GB, of 9,883 taken all round in the catalogue), 1,014
buildings read. Of the 228 read fronts of 1895 to 1939 only 6 are red brick, so the fronts of
those periods that were not read are now brick as rarely as that, not one in three. Checked by eye
on eleven buildings: four of five brick readings were right (the fifth, a dark soffit, is now
ruled out) and three of five bay counts, after which a beat far from the period's own bays is no
longer believed (135 fronts keep a bay reading).

What it does not do. It reads 1,014 of the 2,313 buildings that stand before a camera: 589 are
hidden from every camera and 710 showed too little wall (leaves in summer, when most of the
photographs were taken; sky or a street where the footprint misplaces the wall; night). The 4,131
buildings on no photographed street, courtyards mostly, are never read. Yellow brick has the
colour of stone in sun and reads as stone. Floors are not counted on photographs: tried against
IGN's register, the count was right half the time. A front that is not read keeps its variant by
lot, so the worst a wrong reading can do is pick another skin of the same period. No photograph,
no crop and no colour taken from one is shipped: the colours stay the drawn washes.
`fronts: false` in an area's config leaves the step out.

**Looked at, not copied.** The rules were first written from memory of what such fronts look like.
An optional step, `reference` ([pipeline/reference.py](../pipeline/reference.py), `audits: [reference]`),
now fetches a few open-licence street photographs from [Panoramax](https://panoramax.fr), taken
where the dated buildings on both sides of a street are of one period: in the 11th 21 photographs at
18 spots, most of them the City's own survey, 50 MB. These are looked at and nothing more: no step
reads them (the `fronts` step fetches its own), nothing in them is traced or sampled, and they stay
under `data/`, never shipped. What they changed: boulevard stone is a pale cream and faubourg plaster nearly white (both
were too yellow); a balcony stands on brackets and throws a shadow on the wall under it; the main
floors have a moulding over each window; many fronts keep white folding shutters; and about 1900
the boulevards were still built in stone, brick being the exception.

**Decided by a person.** Where the photographs are switched on, the pipeline's last step, `review`
([pipeline/review.py](../pipeline/review.py)), puts the viewer where each camera stood and sets its
picture beside the photograph, period by period, in one page under `data/`. It decides nothing:
each period waits for someone to say `accepted`, or `refine` with a note on what is wrong, and the
build report shows the step as "to look at" until they have. The decisions are kept in
`config/areas/<name>.review.json`, and they lapse when the rules or the cells change, so nobody's
approval outlives what they looked at.

How far to trust it:

- **The year is IGN's, and coarse.** Six dates in ten are a round decade (1880 and 1900 alone are a
  fifth of them), so a building near a cut may sit one period off. A building rebuilt behind an old
  front, or refaced since, is dated by whichever year the register kept.
- **Four buildings in ten have no year.** In the 11th 4,040 of 6,759 are dated. The others are
  mostly courtyard wings and workshops: 2,088 take the period of the dated building they share the
  longest wall with, 628 that of most of the dated buildings within 45 m, 3 the commonest of the
  area. The map shows those paler.
- **The floor count is IGN's too**, and where it does not fit the measured height (one building in
  five that has a count) it is not used.
- **The period is real; the front is its type.** A building of 1865 gets the Haussmann rule, not
  its own front. Where a photograph could be read, brick or stone, the wash and the width of the
  bays are the building's own; where the balconies run, the shutters and everything else are still
  drawn by lot within the period. Most houses built under Haussmann in a faubourg street were plainer than the
  boulevard type drawn here.
- **Landmarks keep their own models**, and shopfronts are drawn as before.

The export writes the period beside the class of each wall and roof vertex, so the cells grow by
nothing. `eras: false` in an area's config leaves the step out; an area exported before the step
existed keeps the one old rule until it is built again.

## Layout

```
config/     areas/<name>.yaml (one per neighbourhood), landmarks/*.yaml (hand models), statues.yaml (corrections to
            statues), sources.yaml (data sources), origin.json (Popincourt's origin)
pipeline/   Python package, one module per step
web/        Vite + TypeScript + PlayCanvas viewer
data/       downloads, intermediate files and viewer data, per area (gitignored, never committed)
AGENTS.md   the brief for a coding agent: how to add a neighbourhood, what to ask the person first
docs/       PIPELINE.md: the steps, the area config, how to build another neighbourhood; stages/: the pictures above
reports/    markdown reports and small figures
```

## Running

The pipeline is meant to be run by a coding agent: open the repository in one and ask it to add an
arrondissement, or any neighbourhood of Paris, following [AGENTS.md](../AGENTS.md). It will ask you for the outline, show you the
download plan before fetching anything, and bring you the report and the decisions that are yours.
The commands below are what it runs.

You will need Python 3.11+ (via `uv`) and, for GLB export, the `gltfpack` binary that `npm install`
puts in `web/node_modules`. The screenshot and smoke scripts also need a headless browser: run
`npx playwright install chromium` once.

The first run downloads its data: about 0.7 GB and four minutes for Charonne, the smaller example
(`--area charonne`), about 1.5 GB for both neighbourhoods, or about 3 GB and a quarter of an hour
more for the whole 11th arrondissement (`--area paris11`), with another 0.65 GB there for the
street photographs the fronts are read from. Canal Saint-Martin (`--area canal`, 0.7 GB)
is the first area outside the 11th.

Nothing is downloaded without your agreement. A run first shows its plan (each source, how many
requests, how much, under which licence and what for) and asks; there is no size limit, and a source
that takes more than 1.5 times what was agreed stops the run and asks again. When a run ends it prints
a report and writes it as a page (`data/areas/<name>/report.html`): one line for each step, saying
what it made, the faults it found, which of them it repaired by itself and which need you, with a map
of the ground that can be reached on foot.

```
cd web && npm install && cd ..
uv sync
uv run python -m pipeline.run --plan   # what the run would download, and stop
uv run python -m pipeline.run      # asks you to agree to the plan, then every step in order; each skips work whose output exists
uv run python -m pipeline.run --area charonne   # the same for another area (config/areas/charonne.yaml)
uv run python -m pipeline.plan --area charonne --approve   # agree to an area's plan where there is no terminal to ask at
uv run python -m pipeline.report --area charonne   # what each step made, the faults it found, what needs a look (--md for a table, --html for the page)
cd web
npm run dev                        # serves the map (AREA=<name> for another area, AREAS=all for every exported one, each at ?area=<name>)
npm run build                      # static bundle in web/dist (cell data copied to dist/data)
npm run screenshots                # six look screenshots into reports/look (headless Chromium)
node scripts/smoke.mjs             # scripted check of controls, collision and gestures
npm run deploy                     # build the map (`paris`: the 3rd, 4th, 10th and 11th so far), draw the link-share picture, publish web/dist to the gh-pages branch
node scripts/preview.mjs           # the picture a shared link shows (web/dist/preview.jpg); SITE_URL=<address> at build time for a fork
```

Downloads stay cached under `data/raw` and are never fetched twice, so you can re-run a failed step.

### The report, and what a build repairs by itself

Each step checks its own work and says what it found. A fault is *repaired* (the pipeline put it right,
and says how), *open* (it needs you, and says what to do) or *noted* (a limit of the data). Some of
what a build now puts right without asking: an outline redrawn since the area was built (it builds
again), an output older than what it is made from (made again), a start point shut in a courtyard
(moved to the nearest pavement), a strip of street the outline cuts off from the rest (left out of the
walk), the street plan's railings standing across a bridge (taken off). What it hands to you: a town
hall or a railway station without its hand model, a bridge model still in draft, a street something closes off, a bridge
that cannot be crossed. A bridge with no model at all stops the build.
The full list is in [docs/PIPELINE.md](PIPELINE.md#faults-found-repaired-or-handed-to-you).

Every build ends by writing the report as one page, `data/areas/<name>/report.html`: what needs a
person first, then every step with what it made and the faults it found.

![The report page of the Canal Saint-Martin build](stages/42_report.png)

The page carries a map of the path check: the ground reached on foot from the start, open ground apart
from it (courtyards, gardens), water, and any strip cut off or closed off.

![The map of where one can walk, from the same page](stages/43_report_walk.png)

Three rules ask for work by hand: an area's town hall gets a hand model and so does a mainline
railway station (the report names one that still wants it), and so does every bridge, which is the
harder rule: the build stops until each has one. The walker climbs a bridge's steps and crosses on its deck: the seven bridges of the Canal Saint-Martin area are the examples
([docs/PIPELINE.md](PIPELINE.md#bridges-the-rule-is-a-hand-model-for-each)). What the pipeline
checks and repairs by itself is listed [there too](PIPELINE.md#faults-found-repaired-or-handed-to-you).

Click to look, walk with WASD, run with Shift, and press `H` for the readout, `L` to switch between
the look pass and grey-box shading, or `M` for the full map. On touch, your left thumb walks (push to
the rim to run) and right thumb looks; triple tap for the readout, four-finger tap for grey-box. Hold
the map to aim and release to jump there; the buttons top left set the hour, the weather and the season, and **Now** puts all three back to Paris as it is. URL parameters
`area`, `x`, `y`, `yaw` and `pitch` pick the area and place the camera (metres east and north of the
area's origin, degrees).

## Reports

- `reports/coverage.md`: street-by-street photo coverage of the first test area.
- `reports/predictions.md`: district-wide estimates recorded before any data was fetched.

## Licence and data

The code is under the [MIT licence](../LICENSE).

The data stays outside this repository under its own licences: OpenStreetMap, Ville de Paris and Apur under
ODbL 1.0, IGN under Licence Ouverte 2.0, and Wikidata under CC0. Sources and credits are in
[ATTRIBUTION.md](../ATTRIBUTION.md) and `config/sources.yaml`. Files the pipeline derives from that
data, including the cells a built viewer serves, carry the same terms, so the viewer shows a credit
line. Please keep it if you host a build. The weather for "Paris now" comes from
[Open-Meteo](https://open-meteo.com/) under CC BY 4.0, and is credited on screen while it is used.

Created in [T3 Code](https://t3.codes).
