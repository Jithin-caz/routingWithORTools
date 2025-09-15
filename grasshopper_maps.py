import requests
import json
import os
from dotenv import load_dotenv
import matplotlib
matplotlib.use('Agg') # Use non-interactive backend to avoid GUI errors
import matplotlib.pyplot as plt
import networkx as nx
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


def get_distance_matrix_graphhopper(api_key, destinations):
    """
    Calculates the A-to-B distance for all pairs of locations using GraphHopper Matrix API.
    """
    logging.info(f"Requesting distance matrix for {len(destinations)} locations.")
    endpoint = f"https://graphhopper.com/api/1/matrix?key={api_key}"
    
    points = [[loc[1], loc[0]] for loc in destinations] # lon, lat format
    payload = {"points": points, "out_arrays": ["distances"], "profile": "car"}

    try:
        response = requests.post(endpoint, json=payload, headers={'Content-Type': 'application/json'})
        response.raise_for_status()
        data = response.json()
        if "distances" in data:
            # Convert meters to km
            distance_matrix = [[round(d / 1000, 2) if d is not None else None for d in row] for row in data['distances']]
            logging.info("Successfully retrieved and processed the distance matrix.")
            return distance_matrix
        else:
            logging.error(f"GraphHopper API Error: {data.get('message', 'Failed to retrieve distance matrix.')}")
            return {"error": data.get('message', 'Failed to retrieve distance matrix.')}
    except requests.exceptions.HTTPError as http_err:
        logging.error(f"HTTP Error calling GraphHopper API: {http_err} - Response: {response.text}")
        return {"error": f"HTTP Error: {http_err} - {response.text}"}
    except requests.exceptions.RequestException as e:
        logging.error(f"Network Error calling GraphHopper API: {e}")
        return {"error": f"Network Error: {e}"}

# Note: The functions below are not used by the Streamlit app but are kept for standalone testing.
# They are now updated with logging as well.

def visualize_distance_matrix_graph(locations, distance_matrix, filename="distance_matrix_graph.png"):
    """
    Creates a graph visualization showing only the nodes and the direct distances between them.
    """
    logging.info("Generating distance matrix graph visualization.")
    plt.figure(figsize=(12, 12))
    G = nx.Graph()

    edge_labels = {}
    for i in range(len(locations)):
        for j in range(i + 1, len(locations)):
            if distance_matrix[i][j] is not None:
                G.add_edge(i, j, weight=distance_matrix[i][j])
                edge_labels[(i, j)] = f"{distance_matrix[i][j]} km"

    pos = nx.spring_layout(G, seed=42)
    nx.draw_networkx_nodes(G, pos, node_color='skyblue', node_size=700)
    nx.draw_networkx_labels(G, pos)
    nx.draw_networkx_edges(G, pos, alpha=0.5, edge_color='gray')
    nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels, font_color='red', font_size=8)
    nx.draw_networkx_nodes(G, pos, nodelist=[0], node_color='green', node_size=800, label='Node 0 (Origin)')
    plt.title("Direct Routes and Distances Between All Nodes")
    plt.legend()
    plt.savefig(filename)
    logging.info(f"Graph of direct distances saved as {filename}")
    plt.close()

def get_optimized_route_graphhopper(api_key, destinations):
    """
    Calculates the optimized route using the GraphHopper Optimization API.
    """
    logging.info(f"Requesting optimized VRP solution from GraphHopper for {len(destinations)} locations.")
    if len(destinations) < 2:
        return {"error": "Please provide at least two destinations."}

    endpoint = f"https://graphhopper.com/api/1/vrp?key={api_key}"
    
    # Assuming the last location is the end point, and all others are services
    vehicle = {
        "vehicle_id": "my_vehicle",
        "start_address": {"location_id": "start", "lat": destinations[0][0], "lon": destinations[0][1]},
        "end_address": {"location_id": "end", "lat": destinations[-1][0], "lon": destinations[-1][1]}
    }
    services = [{
        "id": str(i + 1), "address": {"location_id": f"loc_{i+1}", "lat": lat, "lon": lon}
    } for i, (lat, lon) in enumerate(destinations[1:-1])]

    payload = {"vehicles": [vehicle], "services": services}
    try:
        response = requests.post(endpoint, json=payload)
        response.raise_for_status()
        data = response.json()
        if "solution" in data:
            logging.info("Successfully retrieved VRP solution from GraphHopper.")
            # Process solution... (omitted for brevity as it's complex and not used by main app)
            return data['solution']
        else:
            logging.error(f"GraphHopper VRP API Error: {data.get('message', 'Unknown error')}")
            return {"error": data.get('message', 'An unknown error occurred.')}
    except requests.exceptions.RequestException as e:
        logging.error(f"Network error during GraphHopper VRP call: {e}")
        return {"error": f"Network Error: {e}"}