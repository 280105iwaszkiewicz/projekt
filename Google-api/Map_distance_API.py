from geopy.geocoders import Nominatim
import requests

geolocator=Nominatim(user_agent="Study_panner")
def Distance_and_tiem(Start_address,End_address):

    start_location=geolocator.geocode(Start_address)
    end_location=geolocator.geocode(End_address)

    #Do testów bez serwera OSRM
    # url = f"http://router.project-osrm.org/route/v1/foot/{start_location.longitude},{start_location.latitude};{end_location.longitude},{end_location.latitude}"
    url = f"http://localhost:5000/route/v1/foot/{start_location.longitude},{start_location.latitude};{end_location.longitude},{end_location.latitude}"

    response = requests.get(url)

    data = response.json()
    return_data=[round(data['routes'][0]['distance']),round(data["routes"][0]["duration"])]

    #Zwraca odległośc w metrach oraz czas w sekundach
    return (return_data[0],return_data[1])

# print(Distance_and_tiem("Wybrzeże Wyspiańskiego 27, 50-370 Wrocław, Polska","Janiszewskiego 7, 50-372 Wrocław"))