import streamlit as st
from streamlit_folium import st_folium
import folium
import requests
import os
from dotenv import load_dotenv
import logging

# Import local modules
from gen_ai import parse_natural_language_query
from grasshopper_maps import get_distance_matrix_graphhopper
import orToolsNewMain as ortools_solver

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

st.set_page_config(layout="wide")

# Initialize session state keys
if 'destinations' not in st.session_state:
    st.session_state['destinations'] = ['']
if 'loads' not in st.session_state:
    st.session_state['loads'] = [0]

# --- Sidebar/Left Panel ---
st.sidebar.image("https://i.imgur.com/vVw2G73.png", width=150) # Example Logo
st.sidebar.markdown("# Route Assistant")

# --- Helper functions ---
def reset_route_state():
    """Clears all session state variables related to a calculated route."""
    keys_to_clear = [
        'source_name', 'destination_names', 'loads', 'src_coords', 'dest_coords_list',
        'route_polyline', 'ortools_solution_text', 'ortools_plot_image', 'ortools_routes',
        'location_to_edit'
    ]
    logging.info("Resetting route state.")
    for key in keys_to_clear:
        if key in st.session_state:
            del st.session_state[key]

# Load API Keys
load_dotenv()
ORS_API_KEY = os.getenv("ORS_API_KEY")
GRAPHHOPPER_API_KEY = os.getenv("GRAPHHOPPER_API_KEY")

def get_route_polyline(coords_list, mode="Car"):
    """Fetches a route polyline from OpenRouteService for drawing on the map."""
    if not ORS_API_KEY:
        st.sidebar.warning("OpenRouteService API key not set. Map polylines will not be drawn.")
        return None
    if not coords_list or len(coords_list) < 2:
        return None
    
    logging.info(f"Requesting route polyline for {len(coords_list)} coordinates.")
    mode_map = {"Car": "driving-car", "Bike": "cycling-regular", "Bus": "driving-hgv", "Walk": "foot-walking"}
    profile = mode_map.get(mode, "driving-car")
    url = f"https://api.openrouteservice.org/v2/directions/{profile}"
    headers = {"Authorization": ORS_API_KEY, "Content-Type": "application/json"}
    coordinates = [[coord[1], coord[0]] for coord in coords_list] # ORS expects [lon, lat]
    body = {"coordinates": coordinates}

    try:
        resp = requests.post(url, json=body, headers=headers)
        resp.raise_for_status()
        data = resp.json()

        # --- IMPROVED ERROR HANDLING ---
        # Check for an error message in the API response before trying to access data
        if 'error' in data:
            error_message = data['error'].get('message', str(data['error']))
            logging.error(f"ORS API Error: {error_message}")
            st.sidebar.error(f"ORS Map Error: {error_message}")
            return None
        
        route_coords = data['features'][0]['geometry']['coordinates']
        return [[lat, lng] for lng, lat in route_coords] # Return as [lat, lon] for Folium
    
    except requests.exceptions.HTTPError as http_err:
        logging.error(f"HTTP Error fetching route from ORS: {http_err} - Response: {resp.text}")
        st.sidebar.error(f"Could not draw route on map. HTTP Error: {http_err}")
        return None
    except Exception as e:
        logging.error(f"Error fetching route from ORS: {e}")
        st.sidebar.error(f"Could not draw route on map: {e}")
        return None

# --- Main Layout ---
col1, col2 = st.columns([1, 2])

with col1:
    st.markdown("## VRP Solver")
    user_msg = st.text_area(
        "**Describe Your Routing Problem**", 
        placeholder="Example: From Mavelikara to Kochi with 50kg and Alappuzha with 30kg using 2 vans with 100kg capacity each.",
        key="chat_input"
    )

    if st.button("Solve Optimal Route", key="chat_send") and user_msg:
        if not GRAPHHOPPER_API_KEY:
            st.error("FATAL ERROR: GraphHopper API key is not configured. Please add it to your .env file.")
            st.stop()
            
        reset_route_state()
        logging.info(f"User submitted VRP query: {user_msg}")
        with st.spinner("1/4: AI is parsing your request..."):
            ai_msg = parse_natural_language_query(user_msg)
        
        if 'error' in ai_msg:
            st.error(f"AI Assistant Error: {ai_msg['error']}")
            logging.error(f"AI parsing failed. Raw response: {ai_msg.get('raw_response')}")
        else:
            st.markdown("---")
            st.markdown("**AI Parsed Data:**")
            st.json(ai_msg)
            
            source_obj = ai_msg.get('source', {})
            dest_objs = ai_msg.get('destinations', [])
            fleet_info = ai_msg.get('fleet', {})
            
            st.session_state['source_name'] = source_obj.get('name')
            st.session_state['src_coords'] = source_obj.get('coords')
            st.session_state['destination_names'] = [d.get('name') for d in dest_objs]
            st.session_state['dest_coords_list'] = [d.get('coords') for d in dest_objs]
            st.session_state['loads'] = ai_msg.get('loads', [])
            
            try:
                all_locations = [st.session_state['src_coords']] + st.session_state['dest_coords_list']
                num_nodes = len(all_locations)
                demands = [0] + st.session_state.get('loads', [0] * (num_nodes - 1))
                num_vehicles = fleet_info.get('num_vehicles', 1)
                vehicle_capacities = fleet_info.get('capacities', [1500] * num_vehicles)
                starts = [0] * num_vehicles
                ends = [0] * num_vehicles
                
                with st.spinner("2/4: Calculating distance matrix via GraphHopper..."):
                    distance_matrix = get_distance_matrix_graphhopper(GRAPHHOPPER_API_KEY, all_locations)
                
                if isinstance(distance_matrix, dict) and "error" in distance_matrix:
                    st.error(f"GraphHopper Error: {distance_matrix['error']}")
                    logging.error(f"GraphHopper Error: {distance_matrix['error']}")
                else:
                    with st.spinner("3/4: Running OR-Tools solver..."):
                        solution_text, plot_image_bytes, all_routes = ortools_solver.run_or_tools_solver(
                            num_nodes, demands, num_vehicles, vehicle_capacities, starts, ends, distance_matrix
                        )
                    
                    st.session_state['ortools_solution_text'] = solution_text
                    st.session_state['ortools_plot_image'] = plot_image_bytes
                    st.session_state['ortools_routes'] = all_routes
                    
                    with st.spinner("4/4: Finalizing map..."):
                        st.success("VRP solution found!")
                        logging.info("VRP Process completed successfully.")
            except Exception as e:
                st.error(f"An unexpected error occurred during VRP solving: {e}")
                logging.exception("An exception occurred in the main VRP solving block.")

    if 'ortools_solution_text' in st.session_state:
        st.markdown("---")
        st.markdown("### OR-Tools VRP Solution")
        
        with st.expander("📍 **Show Location Key**", expanded=True):
            if st.session_state.get('source_name'):
                st.markdown(f"* **Node 0**: {st.session_state['source_name']} (Source)")
            if st.session_state.get('destination_names'):
                for i, name in enumerate(st.session_state['destination_names']):
                    st.markdown(f"* **Node {i+1}**: {name}")

        st.markdown(st.session_state['ortools_solution_text'])
        if st.session_state['ortools_plot_image']:
            st.image(st.session_state['ortools_plot_image'], caption="OR-Tools VRP Solution Graph")


# --- Map display column ---
with col2:
    st.markdown("## Geographical Map")
    map_center = [9.2475, 76.5428] # Default to Mavelikara
    zoom = 10
    if st.session_state.get('src_coords'):
        map_center = st.session_state['src_coords']
    
    m = folium.Map(location=map_center, zoom_start=zoom)

    if st.session_state.get('src_coords'):
        folium.Marker(
            st.session_state['src_coords'], 
            tooltip=f"Source: {st.session_state.get('source_name', 'Node 0')} (Node 0)", 
            icon=folium.Icon(color='green', icon='star')
        ).add_to(m)
    
    for i, dest_coords in enumerate(st.session_state.get('dest_coords_list', [])):
        if dest_coords:
            folium.Marker(
                dest_coords, 
                tooltip=f"Destination: {st.session_state.get('destination_names', [])[i]} (Node {i+1})", 
                icon=folium.Icon(color='red', icon='info-sign')
            ).add_to(m)

    if 'ortools_routes' in st.session_state and st.session_state['ortools_routes']:
        logging.info("Drawing OR-Tools routes on the map.")
        colors = ['blue', 'purple', 'orange', 'darkred', 'lightred', 'darkgreen']
        all_locations = [st.session_state['src_coords']] + st.session_state['dest_coords_list']
        
        for i, route_indices in enumerate(st.session_state['ortools_routes']):
            route_coords = [all_locations[idx] for idx in route_indices]
            polyline = get_route_polyline(route_coords)
            if polyline:
                folium.PolyLine(
                    polyline, color=colors[i % len(colors)], weight=5,
                    opacity=0.8, tooltip=f'Vehicle {i}'
                ).add_to(m)
    
    st_folium(m, width=725, height=500, key="main_map")