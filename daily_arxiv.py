import datetime
import json
import arxiv
import os
import tempfile

def get_authors(authors, first_author = False):
    output = str()
    if first_author == False:
        output = ", ".join(str(author) for author in authors)
    else:
        output = authors[0]
    return output
def sort_papers(papers):
    output = dict()
    keys = list(papers.keys())
    keys.sort(reverse=True)
    for key in keys:
        output[key] = papers[key]
    return output    

def get_daily_papers(topic,query="neutrino", max_results=2, client=None):
    """
    @param topic: str
    @param query: str
    @return paper_with_code: dict
    """

    print(query)
    # output 
    content = dict() 
    
    search_engine = arxiv.Search(
        query = query,
        max_results = max_results,
        sort_by = arxiv.SortCriterion.SubmittedDate
    )

    if client is None:
        client = arxiv.Client()
    for result in client.results(search_engine):

        paper_id       = result.get_short_id()
        paper_title    = result.title
        paper_url      = result.entry_id

        paper_abstract = result.summary.replace("\n"," ")
        paper_abstract = paper_abstract.replace("_", r"\_")
        paper_abstract = paper_abstract.replace("|", r"\|")
        #paper_abstract = re.split(r'(?<!\w\.\w.)(?<![A-Z][a-z]\.)(?<=\.|\?)\s', paper_abstract)
        paper_authors  = get_authors(result.authors)
        paper_first_author = get_authors(result.authors,first_author = True)
        primary_category = result.primary_category

        publish_time = result.published.date()
        DateNow = datetime.date.today()
        d = datetime.timedelta(days = 2)
        if publish_time < DateNow-d:
            continue

        print("Time = ", publish_time ,
              " title = ", paper_title,
              " author = ", paper_first_author)

        # eg: 2108.09112v1 -> 2108.09112
        ver_pos = paper_id.find('v')
        if ver_pos == -1:
            paper_key = paper_id
        else:
            paper_key = paper_id[0:ver_pos] 

        #content[paper_key] = f"|**{publish_time}**|**{paper_title}**|{paper_first_author} et.al.|[{paper_id}]({paper_url})|\n"
        content[paper_key] = f"{publish_time}, **{paper_title}**, {paper_first_author} et.al., [{paper_id}]({paper_url})\n\n {paper_abstract}\n\n"
    data = {topic:content}
    
    return data 

def update_json_file(filename,data_all):
    try:
        with open(filename, "r", encoding="utf-8") as f:
            content = f.read()
    except FileNotFoundError:
        content = ""
    m = json.loads(content) if content else {}
            
    json_data = m.copy() 
    
    # update papers in each keywords         
    for data in data_all:
        for keyword in data.keys():
            papers = data[keyword]

            if keyword in json_data.keys():
                json_data[keyword].update(papers)
            else:
                json_data[keyword] = papers

    # Write to a sibling temporary file, then replace only after serialization.
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=os.path.dirname(os.path.abspath(filename)),
            delete=False
        ) as f:
            temp_name = f.name
            json.dump(json_data, f)
        os.replace(temp_name, filename)
    finally:
        if temp_name is not None and os.path.exists(temp_name):
            os.unlink(temp_name)
    
def json_to_md(filename):
    """
    @param filename: str
    @return None
    """
    
    DateNow = datetime.date.today()
    DateNow = str(DateNow)
    DateNow = DateNow.replace('-','.')
    
    with open(filename,"r") as f:
        content = f.read()
        if not content:
            data = {}
        else:
            data = json.loads(content)

    md_filename = "_pages/cv_arxiv_daily.md"  
      
    # clean cv_arxiv_daily.md if daily already exist else create it
    with open(md_filename,"w+") as f:
        pass

    # write data into README.md
    with open(md_filename,"a+") as f:
        
        f.write(
'''---
layout: page
title: dailyArxiv
permalink: /dailyarxiv/
description: A daily update of the arxiv
nav: true
nav_order: 6
display_categories: [work, fun]
horizontal: false
mathjax: true
aside:
  toc: true
---\n'''
               )
        
        f.write("\n Updated on " + DateNow + "\n")
        
        for keyword in data.keys():
            day_content = data[keyword]
            len_day_content = len(day_content)
            #if not day_content:
            #    continue
            # the head of each part
            f.write(f"# {keyword} ({len_day_content})\n\n")
            #f.write("|Publish Date|Title|Authors|PDF|\n" + "|---|---|---|---|\n")
            # sort papers by date
            day_content = sort_papers(day_content)
        
            for _,v in day_content.items():
                if v is not None:
                    f.write(v)

            #f.write(f"\n")
    print("finished")     

if __name__ == "__main__":

    data_collector = []
    keywords = dict()
    keywords["neutrino"]    = "all:neutrino"
    keywords["dark matter"] = 'all:"dark matter" NOT all:neutrino'
    keywords["supernova"]   = 'all:supernova NOT all:neutrino'
 
    client = arxiv.Client()
    for topic,keyword in keywords.items():
 
        print("Keyword: " + topic)
        data = get_daily_papers(topic, query = keyword, max_results = 100, client=client)
        data_collector.append(data)
        print("\n")

    # update README.md file
    json_file = "cv-arxiv-daily.json"
    # update json data
    update_json_file(json_file,data_collector)
    # json data to markdown
    json_to_md(json_file)
