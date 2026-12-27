# Integrated Game with multiple modules
This game is at its core an RPG. it needs to integrate the farm and modules into it

## Rules for implementation
- All of the game must be able to be linked to flet ui
- the main.py is the RPG game and its contents include all the non farm and Modules files
- farm is the farm directory and its contents
- Modules is the Modules directory and its contents
- Functionality is priority 1
	- if the game has to be restructured ensure the game does not decrease in functionality
	- the game should stay the RPG maingame and the secondary priority is to expand the rpg
		- The module integration should serve to provide benefit to the RPG in currency and exp from a module is locked to that module, it is not RPG game experience points.
		- maze.py is integrated as a piece of the RPG maingame.

##1.  Farm integration
- farm must be linked to main.py and give the user a sub game that can give them Silver instead of the currency in the farm.
- the fishing tab within farm must be taken out of farm and added as a tab on the RPG main.py
	- Selling fish and bait should give Silver and later Gold for Higher Rarity Fish instead of farm currency
- the casino tab must be integrated into the RPG currency to be able to gamble using Silver, Gold, Platinum or Gem

##2.  Modules integration
- maze.py should be implemented where when a player is exploring a local enviroment as a default "exploration" without a ending the exploration after a fixed number of moves instead spawning a random encounter after a fixed number of steps with higher difficulty areas having less steps to encounter.
	- on spawn of "maze" a few fixed locations should be loot, and when the user reaches those locations even if they are dead ends they grant a chest.
- game.py is a gauntlet, and depending on the number of enemies defeated before death they should recieve increasing random rewards.
	- starting reward with common and going up to mythic based on monster kill count.
	- user should only be able to do gauntlet 1x per 24hrs reset at midnight.
- train.py should be a training tab that cities may or may not have.
	- exhaustion should reset at midnight allowing a 1x per day use of training
##3.  Rpg fix
- fix the combat in the main game so that the alchemist has his golem aura and a golem attack to start, and the shaman has a spirit guid aura and a spirit guid attack to start.
	- give character options for attacks and auras and spells strting for level 1
	- when a player kills a frontline  monster have loot drop and then have the next monster become the frontline
	- let characters target any or all of the current monsters with attack/spells/abilities
	- remove rest/heal button from during combat
	- give the Priest and Shaman a spell that can heal some or all arty members
	- allow more than one spell to be actively able to be used during combat select active spells in spell book and dropdown menue during combat.
- make the main game ui more user friendly and ensure that full game is fuctioning rebuild the ui shell as necessary.
- fix any and all logic/syntax  error in the game.
- make the offline adventuring happen whether or nor the toggle is activated, when a player has a party saved and they are not actively playing the game the adventuring triggers.
- expand on current game questline to have multiple non-main questlines that seem conherent and can be started via random quest.
	- include lock that when a non-main quest has had a quest complted they must finish the questline before starting a new non-main questline.
		- while on a non-main questline they may still hav a main questline active and still get random non-questline quests in bounty board
- all quests have a random rarity and difficulty increases and gear increases based on such.
- rework Skill tree and Spellbook to be more dynamic and allow for varying user gameplay
	- allow there to be delineation between character classes
	- Alchemist should focus primarily of their Golem with differnet version doing different things and only havinf one golem active at a time.
	- Shaman should focus on their Spirit Guardians with each doing something different they may have up to 3 spirit guardians active at one time
	- May sure the ultimate Spell for each magic user feels powerful and impactful and gated by lvl and skill tree choices, give different options one for each skill tree branch for each mafic chracter.
	- Give each non-magic character an ultimate ability that fits the flavor of their class gated by lvl and skill tree choices one ultimate per skill tree-branch per class.
- There should not be a character lvl max or a monster power max, these should continue to grow.
- the ability to generate random world map locations for the party to interact with should not run out of options as the character advance through the game.
	- There should be a fixed and static number of cities in static locations but monster encampments lairs and wilderness locations should be mutable.
	- The geography and emviroment of the world should be static as a forest doesn't often move neither do mountains, streams, oceans, plains or other geography, but what the players encounter within the geography and the monster lairs/ minor locations within the geogrpahy are mutable and thus can be random and when no longer a part of a quest can dissappear.

##4.  Hardening and audit
1. Perfom a full game hardending audit including adversarial audit.
2. Create full test suit to test for each and every piece of game functionaity.
3. Perform full audit of test suit.
4. Run test suit.

##5. Test functionality
1. using whatever means necessary imcluding emulators and docker as needed test that every button and page within the ui fuctions and does as expected.
2. Audit user friendliness and enjoyablity rate based on difficulty.

##6. Final Recomendations
1.  Propose any additional feature that the game might include to increase enjoyablity and user friendliness.
2.  If scaling of enemy strength is necessary in later levels because of implementation propose a good scaling metric
3.  If additional prefix suffix or items should be added to make tabs seem connected please give suggestions.
