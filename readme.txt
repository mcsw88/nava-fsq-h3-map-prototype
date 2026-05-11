1. cd C:\Users\mcsw8\OneDrive\Desktop\dev\nava-data
프로젝트 기준 위치로 이동

2. .\.venv\Scripts\Activate.ps1
가상환경 켜기
정상이라면 앞에 : (.venv) PS C:\Users\mcsw8\OneDrive\Desktop\dev\nava-data>

3. dir C:\nava-fsq\output
데이터 파일이 살아있는지 확인
여기서 최소 이 파일들이 보여야 함.
map_tokyo_sample.html
tokyo_poi_sample.geojson
tokyo_h3_density.geojson
tokyo_fsq_places.parquet

4. cd C:\nava-fsq\output
python -m http.server 8000

정상출력 : Serving HTTP on :: port 8000
서버켜기.

5. http://localhost:8000/map_tokyo_sample.html
브라우저 열기.

6. 확인 기준
1) 낮은 줌에서 H3 셀이 보이는지
2) H3 셀 클릭 시 주황색 선택 셀이 유지되는지
3) 줌을 올려도 선택 셀 outline이 남는지
4) 선택 셀 안 POI만 밝게 보이는지
5) 선택 셀 밖 POI가 흐리게 보이는지
6) POI 클릭 시 상세 팝업이 뜨는지

7. 내일 이어서 할 작업.

선택된 H3 셀 내부 POI 리스트 패널
예시 :
선택 구역 POI 312개

음식 88
카페 41
상점 56
술집 23
문화 12

POI 목록
1. 로손 道玄坂二丁目店
2. スーツセレクト 渋谷文化村通り店
3. myall
...