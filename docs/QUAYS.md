# Drawing a river bank you can walk on

In our first model of Paris’s 4th arrondissement, the street beside the Seine slid down to the water.

Popincourt’s Python pipeline turns open data into map cells. As you walk through Paris in a browser,
PlayCanvas draws them in ink and watercolour using WebGL2. IGN’s LiDAR HD laser survey supplies
ground heights. OpenStreetMap supplies water outlines and, with the City of Paris, street plans.
Photographs serve only as references.

## Where the walls went

In cross section, the street ends at a retaining wall. Several metres below it runs the **lower quay**,
the walkway beside the water. A second wall drops another three metres or so to the river. The
survey’s ground model spread each drop over about ten metres. We stretched triangles across that
surface, two to each 7.5 m square, and softened the drops further.

On 29 December 2026 we sorted the individual survey points, called **returns**, onto a 1 m grid.
We looked for ground touching the water, at least 1.2 m below nearby streets and no more than
three quarters of the way up from water to street. We drew a wall with a low stone barrier, the
parapet, along the street. You could look down onto the quay. You couldn’t go down there yet.

## Getting down to the water

We gave the viewer two height grids, or **sheets**, one for the street and one for the quay.
Your route determined which supported you. You could cross a bridge or walk underneath it.

We built ramps into the ground and [drafted each stairway](../config/stairs.yaml) from the returns.
Many flights run along the wall, entered sideways through the parapet. We took both end heights
from the drawn ground. Sampling the quay on a separate 5 m grid left feet half a metre in the air.
Reading the visible triangles fixed that.

The quay itself still had metre-high humps and hollows where the survey picked up stairs, the foot
of the wall and the slope into the water. We smoothed it by taking the median height up to 4 m
either side of each point. The stairways could now be tested on foot, though 85 entries still
awaited inspection. Some walls followed the grid in little steps.

## One height for 520 metres

How much detail would we lose by giving the west quay of the port de l’Arsenal, a basin off
the Seine, one height?

Very little. Over 520 m, half the 20,308 returns lay within 5 cm of the median elevation of 30.46 m.
The quay was only 5 to 6 m wide. Our smoothing window reached far enough to take in the top of
the wall. Over a third of the quay’s length, the paving climbed as much as 4 m up the wall.

![The west quay looking south, with a steep bank on the left and a level path on the right.](quays/west.png)

*Looking south, the smoothed bank (left) gives way to a level path (right).*

We drew [straight-edged outlines](../config/quays.yaml) by hand using the returns and mapped walls.
Each piece got one median height, or two end heights for a ramp. We put walls only where a piece
met the street. One stairway now ended 1.3 m behind the straightened wall. We shifted it 1.85 m
towards the water. The district’s path check went from 35 stairways out of 36 to all 36.

## Who else uses the ground?

Pedestrians were walking in mid-air. We had carried the street sheet level across the basin,
and simulated pedestrians and cars used it everywhere. We split their routes at the quay outline,
assigned each stretch its own sheet and reconnected the ends only where the heights met. At a wall,
pedestrians turn back. They still can’t use stairs.

![Pedestrians across the basin at the top of the wall and then beside the boats.](quays/people.png)

*Pedestrians float at street height (left) until their routes follow the quay (right).*

Photographs guided the paving joints. We gave the water and its stone edging one straight line,
with mooring bollards every 12 m and service posts every 24 m along the west quay.

![Large paving slabs on the west quay and rows of small stone blocks on the east promenade.](quays/paving.png)

*Broad slabs line the west quay (left) and small granite blocks cover the east promenade (right).*

We opened a passage through Pont Morland’s west support, down a ramp beside the lock and under
the Voie Mazas to the Seine. We also modelled the footbridge over the lock by hand.

![Pont Morland before and after the pedestrian passage opened beside the lock.](quays/passage.png)

*In the second view, the middle arch beside the two pedestrians leads through the bridge.*

## From one basin to a river

We took the method to the Seine in three rounds on 30 and 31 December 2026. First we followed
the right bank from the Voie Mazas through the ports Henri IV and des Célestins to Pont Marie.
At the Célestins the promenade of granite blocks and the asphalt road share one gentle incline,
with mooring bollards every 15 m along the kerb.
A ramp climbing beside the road needed a different treatment. If the two surfaces
touched, the ground sloped sideways between them. Leaving a strip 0.8 m wide on the street sheet
gave us a retaining wall and parapet instead.

Next we continued to Pont au Change. The promenade needed a short connecting piece under Pont
Marie. It passed under the arches of Pont Louis-Philippe, Pont d’Arcole and Pont Notre-Dame at its
own level, then ended at a tunnel mouth. At the port de l’Hôtel de Ville our bridge rule had
dismissed a footbridge because it crossed dry land. Once we drew the road beneath it, the railings
stood across the road. We [modelled the span and its solid ramp](../config/landmarks/bridge_45173100.yaml)
by hand.

![The Hôtel de Ville footbridge seen from opposite ends of the road beneath it.](quays/footbridge.png)

*You can walk beneath the span, but the ramp is solid down to the road.*

The path check reported 1,109 m² of inaccessible street at the quai de Gesvres. Its single grid
cut the lower road at every bridge. In the viewer we could walk straight through. We changed the
check to report such stretches separately from blocked streets.

Finally we drew the narrow quays below the quai de Bourbon, the quai d’Anjou and Square Barye
on the Île Saint-Louis. At Anjou we routed the walk between the trees and the water.
At Barye half the returns fell within 3 cm of 28.42 m. Along the island,
the mapped water sometimes stopped 3 to 4 m short of the stone edging, leaving paving beyond it.
We extended the outlines 12 m into the river and brought the water up to the edging.

At the quai de Béthune and on the south face of the Île de la Cité in the 4th, the same gap
had invented a lower quay. The returns showed the street continuing to the wall. A photograph
confirmed the arrangement on the Cité. We marked both stretches as having no lower quay.

![A straight waterline below a jagged wall top on the Île de la Cité.](quays/cite.png)

*On the Cité the wall now meets the river directly, but its top still climbs in steps.*

## What we would do again

Measure one known surface before smoothing it. Work a stretch at a time between bridges.
Decide how the walk passes each bridge first, then cut both adjoining outlines on the same line beneath it.
Where a hand-drawn stretch meets an automatically drawn one, leave a metre between them and
bridge it with a short walking surface.

Compare file hashes across the whole map after a local edit. At the Arsenal, sampling a wall
from the opposite end could shift its parapet. Merging all the river’s lines at once
moved parapets and booksellers’ boxes up to a kilometre away. Working line by line helped, until
we sampled a kilometre-long outline every 2 m from one end. An edit then shifted wall ends by
up to 2 m, 400 m away. We now sample each segment from its own ends. Even a shopfront count
carried over from the previous cell made unchanged work look different.

Check the route on foot as well as on a grid. In the 4th, the path check reached 83% of the lower
quay area. Its 0.5 m grid missed a stairway 1.6 m wide on the quai de Bourbon.
The [viewer](../web/scripts/quays.mjs) passed all 15 checks, walking all 31 drawn stairways
down and up and all ten routes both ways.

## What is still unsolved

The number of stairway drafts fell from 85 to 50. We recorded reasons for leaving out 33 entries,
including steps into the water, into a monument and down to a ledge 1.5 m wide that we omitted under Pont de Sully.

Narrow ramps dip by up to 0.6 m across their width. They need a finer grid or separate decks.
The quay below the quai d’Orléans is only 2 to 3 m wide, too narrow for our 7.5 m grid,
so it still uses the old rule. The wall at Béthune steps like the one on the Cité.
We omitted the road tunnels. Two sheets leave the Arsenal garden a level short,
and the district boundary stops the walk halfway across the lock. The left bank and the
rest of the Seine await the same work. We have no record of a walk on a real phone since these changes.
