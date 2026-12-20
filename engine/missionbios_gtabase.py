# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Short descriptions for the story missions the game has no replay text for (engine/missionbios.py holds the game's
own; those are never replaced). Source 'gtabase-summary': each text was written for Save Garage from the facts on the
mission's page in GTABase.com's GTA 6 missions guide (https://www.gtabase.com/gta-6/missions/<slug>; the owner approved
using GTABase with credit, 13 Dec 2026), not copied from it: one or two plain sentences on who, where and what the job
is, in the tone and length of the game's replay texts, with no walkthrough steps and no outcome or twist beyond the
mission's premise. Names and places are only the page's. English, like the game's texts. Credited at the bottom of the
Missions tab ("Mission images and some descriptions: GTABase.com"), in the Credits view and in CREDITS.md.

SUMMARIES: {mission 'bio' id (engine/missions.py): {'text', 'slug'}} (slug: the GTABase page the facts are from, the
same as tools/missionimages_gtabase.json's).
NO_BIO: {mission id: why it has no description}: missions with neither the game's text nor a GTABase page to write from.
Nothing here is invented to fill a gap."""

SOURCE = {'name': 'GTABase.com', 'url': 'https://www.gtabase.com/gta-6/missions/', 'kind': 'gtabase-summary'}

SUMMARIES = {
    # chapter 1
    'int_chase': {'slug': 'gone-fishing', 'text': "Jason and Cal take a boat out to pick up the drug packages Donnie drops from his plane. When Donnie's deal with the Kingfishers goes bad, Jason has to go into their territory in Pelican Valley to get him back."},
    'ft_amuco': {'slug': 'gear-up', 'text': "Jason needs a new longarm, so he heads to the Ammu-Nation store near his house, where the clerk, Andrew, lets him pick either a shotgun or a tactical rifle."},
    'ft_kmodshp': {'slug': 'just-a-scratch', 'text': "Jason's beaten-up '70 Ganado needs some work, so he takes it to Coastal Auto Care, where Joey can fix the engine and give it a new coat of paint."},
    'com_kbos_shop': {'slug': 'lab-fees', 'text': "Brian sends Jason to collect the rent from one of his tenants, a gift shop that hides an acid lab in its back room, but the clerk behind the register can't pay."},
    'com_kbos_radr': {'slug': 'hey-arnold', 'text': "Arnold, Brian's broker for years, has gone quiet since the trouble with the Kingfishers. Jason picks up Cal, and the two head south to Maroon Key to look for him near the radar station."},
    'int_bank': {'slug': 'buck-me', 'text': "Lucia's community service pay has to go into a bank account, and neither she nor Jason has one. The two meet at the Fleeca bank in Key Lento to see about opening one."},
    'com_kbos_plndate': {'slug': 'down-to-earth', 'text': "Brian has a new job for Jason at the marina, and Lucia tags along, curious to see what his work involves. After cleaning a boat, the two fly a seaplane out to collect a package from smugglers in the northwest of Mariana County."},
    'com_sfh_fltpk': {'slug': 'building-a-life', 'text': "Back at Jason's house, Lucia is struggling to put a coffee table together. Jason helps her finish it as the two make the place their home, and he shows her how to hold a gun."},
    'com_kbos_clean': {'slug': 'don-gone', 'text': "Brian sends Jason to Donnie's trailer in Key Lento to pack up his things and get rid of his car, so it looks as if Donnie left town and nothing ties him to Brian's operation."},
    'bil_pick': {'slug': 'tourist-trap', 'text': "Jason and Lucia take the job Mattia offered them. He leaves them at the Visitor Center, where they are to collect a bag from a locker at the end of a long walkway."},
    'bil_house': {'slug': 'home-sweet-home', 'text': "Lucia heads back to Jason's house in Key Lento to grab his stash and a few of his belongings before she and Jason leave town for good."},
    'bil_wheel': {'slug': 'discharge-time', 'text': "Lucia hurries to Vice City Hospital to get Jason out in a wheelchair, and the two of them have to fight their way out together when trouble catches up with them."},
    # chapter 2
    'mtl_wake': {'slug': 'whats-in-the-bag', 'text': "Lying low in a Port Gellhorn motel while Jason recovers, Lucia finally goes through the bag they took from the locker: a small statue of a woman and a hard drive they have no way to check."},
    'ft_motel_shop': {'slug': 'just-moved-in', 'text': "Lucia crosses the street from the Starlet Motel to the Alpha convenience store to stock up on supplies, from soup and gauze to hair clippers and a makeup bag, and brings them back to the room."},
    'mtl_check': {'slug': 'take-care-of-jason', 'text': "With Jason laid up in their room at the Starlet Motel, Lucia keeps checking in on him at the end of each day and looks after him while he recovers."},
    'ft_up_mmrent': {'slug': 'behind-on-payments', 'text': "Lucia owes Linda $900 for the room at the Starlet Motel. Once she has raised the cash, she goes to the motel's reception to pay what she owes, and the longer she waits, the higher the rent may go."},
    'mtl_pain': {'slug': 'slam-dunk', 'text': "Jason needs stronger painkillers, and Dunk has a plan to get them. Lucia meets him at his trailer in Port Gellhorn, and the two wait outside a convenience store for a man called Doctor Bill."},
    'mtl_mont': {'slug': 'breakfast-run', 'text': "Jason has finally healed, and he and Lucia decide to go on a robbery spree, starting with Hank's Waffles before moving on to a liquor store and a thrift store."},
    'ho_par_frint': {'slug': 'coffee-break', 'text': "After their run of robberies, Jason and Lucia sit down for coffee in the Starlet Motel's kitchen to plan something bigger, enough to start over in Vice City, where Jason's high school friend Dre'Quan can put them up."},
    'bil_motel': {'slug': 'checking-out', 'text': "With enough money saved, Jason and Lucia pack up their room, check out of the Starlet Motel for good and set off for Vice City to meet Dre'Quan."},
    # chapter 3
    'clb_meet': {'slug': 'welcome-to-vice-city', 'text': "Jason and Lucia reach Vice City and call Dre'Quan, Jason's old friend, who wants to meet at the Jack of Hearts, a strip club in Crosstown that is also home to his record label."},
    'rob_veh': {'slug': 'meet-the-heders', 'text': "Brian and Lori Heder take Jason and Lucia out on a double date at a rooftop bar in the east of Vice City. After dinner, Lucia takes a van to the docks to find a container marked SCOOP."},
    'ant_intro': {'slug': 'dubious-provenance', 'text': "Jason and Lucia want to know what the statue from the locker really is, so they take it to Evelyn Andrews Antiques in Capri, where the British dealer Benedict Halifax offers to appraise it quietly."},
    'rob_drive': {'slug': 'first-impressions', 'text': "Jason and Lucia finally meet Raul. They collect a car from a garage on Waxman Island and drive to the south side of Ocean Beach to pick him up."},
    'rob_bank': {'slug': 'credit-check', 'text': "Raul introduces Jason and Lucia to his crew at his base, among them Andrea, Karim and Felipe, and sends them out on a run of Fleeca bank robberies, starting in Washington Beach."},
    'ban_rescu': {'slug': 'security-expert', 'text': "Raul's heist needs Nicole Park, a security expert for the bank. Jason and Lucia drive to Waning Sands to find her in a guarded house and bring her back to the planning room."},
    'ban_safe': {'slug': 'safe-word', 'text': "For practice, Nicole wants Lucia to crack a smaller version of the bank's safe, and a pornographer called Gil keeps one in his mansion in Peacock Estates. Jason and Lucia sneak onto a film shoot there to take it."},
    'clb_video': {'slug': 'cooties', 'text': "Dre'Quan is making a music video for Cooties, the Dimez's song, with DWNPLY's stolen car as its star, and Lucia joins Roxy and Bae-Luxe on the set in Crosstown."},
    'clb_tower': {'slug': 'bricked-up', 'text': "As long as Jason and Lucia live in the Bayside apartment, they work for Boobie. He sends them to Venture Apartments in Rockridge to collect the bricks of cocaine a gang called San4San owes him."},
    # chapter 4
    'mny_car': {'slug': 'company-cars', 'text': "Valentina has sorted out new cars for Jason and Lucia. Santino, the Y Hotel's concierge, sends them to Status Auto Imports, where each of them gets to pick a car from the showroom."},
    'csc_dig_data': {'slug': 'lawyer-up', 'text': "Valentina has found Jason and Lucia a lawyer. They go to the office of Abe Gonzalez in Downtown Vice City to ask him to take on their legal problems."},
    'clb_heli': {'slug': 'photo-shoot', 'text': "Dre'Quan is doing a promo shoot for the Dimez and asks for help. Jason and Lucia meet him at a building in Tequesta and head up to the roof, where Lucia takes pictures of the Dimez posing in a helicopter."},
    'clb_promo': {'slug': 'watch-it', 'text': "Dre'Quan wants to impress Royce Jones, who owns the VYB nightclub, and needs Jason's help. Before the meeting, Dre'Quan sorts out a Crowex watch and new clothes from Nola in Ocean Beach."},
    'air_gang': {'slug': 'dirty-work', 'text': "Cisco and Nate are on Lucia's side, but Raina still won't warm to her, so Andrea comes up with a plan. Jason and Lucia head for Tequesta's Velvet Palm Motel to get photos of Raina."},
    'air_truck': {'slug': 'power-play', 'text': "Kordell asks Lucia to help his crew with a robbery. While she meets the crew at their base in Salton, Jason sneaks into the building to photograph their heist plans."},
    'air_hack': {'slug': 'delivery-method', 'text': "Andrea has a plan to get Lucia past airport security when the heist day comes. Jason goes undercover at the airport as a food delivery rider to get into the security system."},
    'air_recru': {'slug': 'team-building', 'text': "Kordell calls Lucia to Ajax Gym and takes her to a warehouse, where she has to prove herself to him in a fight before the two head on to a bar in Riverbank."},
    'air_final': {'slug': 'vcia-takedown', 'text': "The airport heist is on. Lucia starts inside Vice City International Airport alongside Nate, while Jason drives the stolen catering truck to the cargo terminal with the crew in the back."},
    'rob_death': {'slug': 'sunset', 'text': "Valentina has found out about the hard drive and is negotiating with the people who want to buy it, Camila Fuentes and Giorgio Gallo. Lucia asks her to move things along, then she and Jason go looking for answers."},
    'bil_confr': {'slug': 'starting-from-zero', 'text': "With the police searching every part of Vice City, Jason and Lucia meet Andrea at the Aqua Stadium, then head to Big House Storage Inc. to meet a contact of Mattia's."},
}

NO_BIO = {
    'com_dlr_cook': "Spin on This: no replay text in the game's decoded tables, and GTABase.com's missions list has no page for it "
                    "(tools/missionimages_gtabase.json 'unmatched'), so there is nothing to write from.",
    'ant_recov': "Dubious Provenance, chapter 4 (the statue's recovery): no replay text in the game's decoded tables, and "
                 "GTABase.com's only Dubious Provenance page is the chapter 3 mission (ant_intro's description); nothing there "
                 "describes this chapter 4 part, so a text for it would be a guess.",
}
