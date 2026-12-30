# Drawing a river bank you can walk on

In our first model of Paris’s 4th arrondissement, the street beside the Seine slid down to the water.

Popincourt’s Python pipeline turns open data into map cells that PlayCanvas and WebGL2 draw in ink
and watercolour as you walk through Paris in a browser. IGN’s LiDAR HD laser survey supplies ground
heights, OpenStreetMap supplies water outlines, and both OpenStreetMap and the City of Paris supply
street plans. Photographs serve only as references.

## Where the walls went

In cross section, the street ends at a retaining wall. Several metres below it runs the **lower quay**,
the walkway beside the water. A second wall drops another three metres or so to the river. The
survey’s ground model spread each drop over about ten metres. We stretched triangles across that
surface, two to each 7.5 m square, and softened the drops further.

On 29 December 2026 we went back to the individual survey points, called **returns**. We sorted
those classified as ground onto a 1 m grid. Around bodies of water of at least two hectares, we
looked for connected ground that reached the water, lay at least 1.2 m below the surrounding streets
and rose no more than three quarters of the way from water to street. Where that ground met the
street we drew a wall topped by a low stone barrier, the parapet. You could look down onto the quay.
You couldn’t go down there yet.

## Getting down to the water

We gave the viewer two height grids, or **sheets**, one for the street and one for the quay.
Your route determined which supported you. You could cross a bridge or walk underneath it.

Ramps belonged to the ground itself. Each stairway needed a [separate entry](../config/stairs.yaml),
first drafted from the returns. Many flights run along the wall, so you enter sideways through a gap
in the parapet. We took the heights at both ends from the drawn ground. Even then, sampling the
quay on a separate 5 m grid could leave your feet half a metre in the air. Reading the very triangles
you could see fixed that.

The quay itself still had metre-high humps and hollows where the survey picked up stairs, the foot
of the wall and the slope into the water. We smoothed it by taking the median height up to 4 m
either side of each point. The stairways could now be tested on foot, though 85 entries still
awaited inspection. Some walls followed the grid in little steps.

## One height for 520 metres

Was the survey too uneven to use directly? On 30 December we tested how much detail we would
lose by giving the whole west quay of the port de l’Arsenal, a basin off the Seine, one height.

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

Pedestrians were still walking in mid-air. We had carried the street sheet level across the basin,
and simulated pedestrians and cars still used it everywhere. We split their routes at the quay outline,
assigned each stretch its own sheet and reconnected the ends only where the heights met. At a wall,
pedestrians turn back. They still can’t use stairs. The final check found all 37 simulated travellers
it sampled over the quays within 30 cm of a supporting surface.

![Pedestrians across the basin at the top of the wall and then beside the boats.](quays/people.png)

*Pedestrians float at street height (left) until their routes follow the quay (right).*

At first our notes from photographs had no effect on the drawing. We added rules for paving joints
and gave the water and its stone edging the same straight line. Along the west quay we placed
mooring bollards every 12 m and water and power posts every 24 m.

![Large paving slabs on the west quay and rows of small stone blocks on the east promenade.](quays/paving.png)

*Broad slabs line the west quay (left) and small granite blocks cover the east promenade (right).*

We opened a passage through the west support of Pont Morland, followed a ramp beside the lock
and continued under the Voie Mazas to the Seine. The [viewer check](../web/scripts/quays.mjs)
walks the route both ways. It also walks onto the footbridge we modelled by hand over the lock.

![Pont Morland before and after the pedestrian passage opened beside the lock.](quays/passage.png)

*In the second view, the middle arch beside the two pedestrians leads through the bridge.*

## What we would do again

Measure the spread of heights on one known surface before smoothing it. Keep samples from across
a wall out of the calculation. Budget time to inspect every outline and stair landing, and test
everyone who uses the ground. Compare file hashes for distant map sections too. Changing one bank
could reverse the order in which we sampled a distant wall and shift its parapet. We now start each
line at a consistent end and process groups of quays separately.

Two sheets still leave the Arsenal garden one level short. A step between terraces becomes a slope
across a 7.5 m square. The district boundary also stops the walk halfway across the lock, within sight
of the garden in the 12th arrondissement. The Seine’s own quays still use the smoothing rule.
They are next, and we’ll extend this report when they’re done.
