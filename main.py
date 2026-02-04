from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import io
import pandas as pd 
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize
import matplotlib.patches as patches
import os 
import numpy as np  
from PIL import Image

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def read_root():
    # Serves the HTML file we just created
    return FileResponse('static/index.html')

# ... existing imports ...

# Load TRACKING Data (Keep this same)
print("⏳ Loading Tracking Data....")
#track_cols = ['gameId', 'playId', 'nflId', 'team', 'jerseyNumber', 'playDirection', 'x', 'y', 's', 'event', 'frameId']
df_tracking = pd.read_csv("rams_game_data.csv")
rams_tracking = df_tracking[df_tracking['team'] == 'LA'].copy()

# NEW: Load PLAYS Data
# NEW: Load PLAYS Data
print("⏳ Loading Playbook Data....")
# ADDED 'absoluteYardlineNumber' to this list
play_cols = ['gameId', 'playId', 'playDescription', 'quarter', 'down', 'yardsToGo', 'possessionTeam', 'absoluteYardlineNumber']
df_plays = pd.read_csv("plays.csv", usecols=play_cols)

target_game_id = rams_tracking['gameId'].unique()[0]
game_plays = df_plays[df_plays['gameId'] == target_game_id].copy()

print(f"✅ Data Loaded. Found {len(game_plays)} plays for Game {target_game_id}.")

def create_football_field(linenumbers=True, endzones=True, highlight_line=False, highlight_line_number=50):

    fig, ax = plt.subplots(figsize=(12, 6.33))
    

    rect = patches.Rectangle((0, 0), 120, 53.3, linewidth=0.1,
                             edgecolor='r', facecolor='darkgreen', zorder=0)
    ax.add_patch(rect)
    
  
    if endzones:
        ez1 = patches.Rectangle((0, 0), 10, 53.3,
                                linewidth=0.1, edgecolor='r', facecolor='navy', alpha=0.6, zorder=0)
        ez2 = patches.Rectangle((110, 0), 10, 53.3,
                                linewidth=0.1, edgecolor='r', facecolor='firebrick', alpha=0.6, zorder=0)
        ax.add_patch(ez1)
        ax.add_patch(ez2)
    

    ax.axvline(x=10, color='white', linewidth=3, zorder=1)
    ax.axvline(x=110, color='white', linewidth=3, zorder=1)


    for x in range(20, 110, 10):
     
        ax.plot([x, x], [0, 53.3], color='white', linewidth=1, linestyle='-', alpha=0.7, zorder=1)
        
   
        if linenumbers:

            number = int(x - 10) if x <= 60 else int(110 - x)
            
      
            ax.text(x, 4, str(number), horizontalalignment='center', 
                    fontsize=20, color='white', fontfamily='monospace', fontweight='bold')
   
            ax.text(x, 53.3 - 4, str(number), horizontalalignment='center', 
                    fontsize=20, color='white', rotation=180, fontfamily='monospace', fontweight='bold')


    for x in range(11, 110): 
    
        ax.plot([x, x], [0.4, 0.7], color='white', alpha=0.5)
        ax.plot([x, x], [53.3 - 0.7, 53.3 - 0.4], color='white', alpha=0.5)
        
   
        ax.plot([x, x], [22.91, 23.57], color='white', alpha=0.5)
        ax.plot([x, x], [29.73, 30.39], color='white', alpha=0.5)
    

    ax.set_xlim(0, 120)
    ax.set_ylim(0, 53.3)
    ax.axis('off')
    
    return fig, ax


import matplotlib.patheffects as path_effects # NEW IMPORT for the "Halo" effect

def gen_multi_route_img(target_play_id, play_data, jersey_list, play_info, defense_data=None):
    fig, ax = create_football_field()
    color_maps = ['Blues', 'Reds', 'Greens', 'Purples', 'Oranges']

    # --- DRAW TV LINES ---
    los = play_info['absoluteYardlineNumber']
    yards_to_go = play_info['yardsToGo']
    direction = play_data.iloc[0]['playDirection']
    
    if direction == 'right':
        first_down_line = los + yards_to_go
    else:
        first_down_line = los - yards_to_go

    ax.axvline(x=los, color='blue', linewidth=2, linestyle='--', alpha=0.8, zorder=5)
    ax.text(los, 50, "LOS", color='blue', fontweight='bold', ha='center', zorder=10)
    
    ax.axvline(x=first_down_line, color='yellow', linewidth=2, linestyle='-', alpha=0.8, zorder=5)
    ax.text(first_down_line, 50, "1st", color='yellow', fontweight='bold', ha='center', zorder=10)
    
    # --- PLOT DEFENSE (GHOST MODE) ---
    if defense_data is not None and not defense_data.empty:
        defender_ids = defense_data['jerseyNumber'].dropna().unique()
        for d_jersey in defender_ids:
            d_df = defense_data[defense_data['jerseyNumber'] == d_jersey].sort_values('frameId')
            if d_df.empty: continue
            
            dx = d_df['x'].values
            dy = d_df['y'].values
            if len(dx) == 0: continue
            
            ax.plot(dx, dy, color='lightgrey', linewidth=2, alpha=0.6, zorder=8)
            ax.scatter(dx[0], dy[0], color='grey', s=10, alpha=0.5, zorder=8)
            ax.text(dx[0], dy[0], f"{int(d_jersey)}", color='grey', fontsize=8, ha='center', zorder=8)
    # ---------------------------------

    # --- PLOT OFFENSE (HEROES) ---
    for i, jersey in enumerate(jersey_list):
        player_df = play_data[play_data['jerseyNumber'] == jersey].sort_values(by='frameId')
        if player_df.empty:
            continue
            
        x = player_df['x'].values
        y = player_df['y'].values
        speed = player_df['s'].values
        max_speed_mph = speed.max() * 2.0455

        # --- NEW: CALCULATE SEPARATION ---
        # 1. Get the final position (End of Route)
        end_x, end_y = x[-1], y[-1]
        final_frame = player_df['frameId'].iloc[-1]
        
        min_dist = float('inf')
        
        # 2. Scan all defenders at that specific frame
        if defense_data is not None and not defense_data.empty:
            # Filter defense for the EXACT same timestamp
            defenders_at_moment = defense_data[defense_data['frameId'] == final_frame]
            
            for _, d_row in defenders_at_moment.iterrows():
                d_x, d_y = d_row['x'], d_row['y']
                # Pythagorean Theorem
                dist = np.sqrt((end_x - d_x)**2 + (end_y - d_y)**2)
                if dist < min_dist:
                    min_dist = dist
        
        # 3. Format the Text
        if min_dist < 100: # Ensure valid distance
            sep_text = f"Sep: {min_dist:.1f} yds"
        else:
            sep_text = "Sep: N/A"
        # ---------------------------------

        points = np.array([x, y]).T.reshape(-1, 1, 2)
        segments = np.concatenate([points[:-1], points[1:]], axis=1)

        cmap_name = color_maps[i % len(color_maps)]
        norm = Normalize(vmin = 0, vmax = 10)
        lc = LineCollection(segments, cmap=cmap_name, norm=norm)
        lc.set_array(speed)
        lc.set_linewidth(3)
        lc.set_alpha(1.0)
        ax.add_collection(lc)

        ax.scatter(x[0], y[0], color='white', s=25, alpha=1.0, zorder=20)
        
        # Update Label with Separation
        label_text = f"#{jersey}\n{max_speed_mph:.1f} MPH\n{sep_text}"
        
        text = ax.text(x[-1], y[-1], label_text, color='white', 
                fontweight='bold', fontsize=9, zorder=25, ha='center', va='center')
        text.set_path_effects([path_effects.withStroke(linewidth=2, foreground='black')])

    ax.set_title(f"Play ID: {target_play_id} | Offense: {jersey_list}", color='white', fontsize=14)

    buf = io.BytesIO()
    plt.savefig(buf, format='png', bbox_inches='tight', facecolor = '#0f172a') 
    buf.seek(0)
    plt.close(fig)
    return buf


@app.get("/plays")
async def get_plays():

    plays_json = game_plays.sort_values('playId')[['playId', 'playDescription', 'quarter', 'down', 'yardsToGo']].to_dict(orient='records')
    return plays_json


@app.get("/plot/{play_id}")
async def get_route_plot(play_id: int, jerseys: str = "10"):
    try:
        jersey_numbers = [int(x) for x in jerseys.split(",")]
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid jersey numbers format.")
    
    # 1. Get Offense Data (User Requested)
    # Filter by GameID to ensure we don't grab other teams' data
    play_data = rams_tracking[
        (rams_tracking['gameId'] == target_game_id) & # <--- CRITICAL FIX
        (rams_tracking['playId'] == play_id) & 
        (rams_tracking['jerseyNumber'].isin(jersey_numbers))
    ].copy()

    if play_data.empty:
        raise HTTPException(status_code=404, detail="No offensive data found.")

    # 2. Get Context (LOS, YardsToGo)
    play_info_row = game_plays[game_plays['playId'] == play_id]
    if play_info_row.empty:
         raise HTTPException(status_code=404, detail="Play context not found.")
    play_info = play_info_row.iloc[0].to_dict()

    # 3. Get Defense Data (Opponents)
    # FIX: Filter by GameID here too!
    defense_data = df_tracking[
        (df_tracking['gameId'] == target_game_id) & # <--- CRITICAL FIX
        (df_tracking['playId'] == play_id) & 
        (df_tracking['team'] != 'LA') & 
        (df_tracking['team'] != 'football') # Remove the ball from the ghost plot
    ].copy()

    # 4. Generate Image
    img_buf = gen_multi_route_img(play_id, play_data, jersey_numbers, play_info, defense_data)
    
    return StreamingResponse(img_buf, media_type="image/png")