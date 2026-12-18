Hide All Except Wheels 1.0.0
============================

A Custom Shaders Patch app that hides every mesh on your car except the
running gear, so you can watch the wheels, brakes, suspension and drivetrain
work on their own.

Visual only. The physics is untouched, nothing is written to the car files,
and everything comes back when isolation goes off, when you change car, or
when AC closes.


Installing
----------
It is already in place: apps\lua\hide all except wheels\. Start AC, open the
app bar on the right, and click the wheel icon. If it is not listed, enable
Lua apps in Content Manager under Settings > Custom Shaders Patch > General.


Using it
--------
The big button at the top turns isolation on and off. Under it are the six
groups that make up "running gear":

  Wheels, tyres and rims            the wheel nodes themselves
  Brake discs, calipers and hubs    DISC_LF and friends, uprights, hubs
  Suspension                        SUSP_LF and friends, arms, dampers, bars
  Axles, driveshafts and gearbox    the parts between engine and wheels
  Engine and engine bay             block, pulleys, radiator, manifolds, turbo
  Exhaust                           pipes and silencers

The number on the right of each row is how many meshes that group is keeping
on this car. Untick a group and those meshes go with the bodywork.

"Wheels only" leaves the four wheels and nothing else. "Everything that turns
or drives" switches all six back on. "Keep the driver" is separate, and off by
default.

Tick "Show the mesh list" to see every mesh with a filled dot for shown and a
hollow one for hidden. Click any mesh to force it the other way; hovering tells
you which word decided it and which group it landed in. "Clear overrides" puts
every by-hand choice back to automatic.


How a mesh is judged
--------------------
Most Assetto Corsa cars give their meshes no useful name. On the Fiat 500 the
rim is "Geometry66" and the tyre beside it "polymsh_detached1". What carries
the meaning is the node the mesh hangs under: WHEEL_LF, then RIM_LF, then the
mesh. So each mesh is judged on its own name first and then on each parent in
turn, and the nearest name that says anything decides. That is what makes this
work on cars whose meshes are all called GeometryNN, which is most of them.

Within a single name a veto word beats a keep word, because every trap in real
car files is that shape: LIGHT_BRAKE is a tail light, not a brake. MOTORHOOD
is the bonnet, not a motor. Taillights_Brake and HANDBRAKE_ANIMATION are not
brakes either, and ARROW_TURBO is a dashboard needle. Those names all come off
cars in this install.

A word only belongs in the veto list if it has to beat a keep word, since
anything no name decides on is hidden anyway. Getting that wrong costs real
parts: earlier drafts vetoed "steer", which also caught STEERINGARM_LF, "lever",
which caught g_Susp_ALever_LF, and "badge", which caught Caliper_Badge_RF. All
three are running gear and all three are kept now. "trim" is still vetoed,
because it contains "rim".

Keep words need the same care. "cylinder" looked obvious for an engine and was
badly wrong: plenty of cars ship with their modelling package's default names,
and the Lotus 72D alone has 150 meshes called Cylinder_NNN which are mostly its
wheels and bodywork. With that word in the engine list, unticking Engine hid
the car's tyres. It asks for "cylinder_head" now.

On top of the words there is one structural rule. Assetto Corsa will only spin
a wheel that hangs under WHEEL_LF and friends, so that layout is a requirement
of the format rather than a naming habit, and it outranks anything a mesh name
says. A mesh under one of those per-corner nodes is running gear even if its
own name trips a veto. That is what rescues the Gram Lights wheels on one of
the cars in here, whose meshes are called Gramlights_57cr and would otherwise
be read as lamps. A vetoed node name does not count for this, so a mod's
WHEEL_ARCH_LF stays the bodywork it is.


What to expect on a given car
-----------------------------
Checked against the cars in this install. Over a 90-car spread, 17,576 meshes
in total, it keeps 4,022 of them -- a little under a quarter:

  wheels    2028        suspension 658        axles etc.  59
  brakes     712        engine     507        exhaust     58

No mesh sitting under a standard WHEEL, SUSP, DISC or HUB node is hidden, and
every car keeps its wheels.

The axles group is small because most AC cars model no driveshaft, diff or
gearbox at all -- that is the car rather than the app. The engine group does
better than you might expect on the swapped drift builds in here, which model
pulleys, intercooler piping, manifolds and so on separately. Open-wheel cars
keep much more of their model, which is right, since much of it is exposed
running gear: the Lotus 72D keeps 82 of its 213 meshes.


If something looks wrong
------------------------
Press Rescan. Then use the mesh list to force whatever the names got wrong;
hovering a mesh shows the word that decided it, which usually explains it in
one glance.
